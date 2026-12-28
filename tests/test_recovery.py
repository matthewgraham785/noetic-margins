import json
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import draft_recovery as drafts
import paper_library as library
import recycle_bin as bin_store
from recovery_case import RecoveryCase


class RecoveryTests(RecoveryCase):
    def test_retention_only_removes_eligible_records(self):
        protected = library.backup_library(backup_type="protected")
        manual = library.backup_library()
        for active in (True, False):
            paper = self.papers[0].copy()
            if not active:
                paper["paper_id"] = str(uuid4())
            record = bin_store.create_record(paper)
            record["deleted_at"] = (datetime.now(timezone.utc) - timedelta(days=45)).isoformat()
            bin_store.save_record(record)
        broken = bin_store.recycle_bin_folder() / "broken.json"
        broken.write_bytes(b"{")
        for i in range(3):
            library.save_papers([dict(self.papers[0], notes=str(i)), self.papers[1]])
            self.assertFalse(library.run_backup_maintenance()["removed"])
        self.assertFalse(bin_store.run_expiration(0)["removed"])
        self.assertEqual(len(bin_store.list_records()[0]), 2)
        library.save_papers(self.papers)
        options = dict(cleanup_enabled=True, automatic_limit=1, scheduled_limit=1)
        names = library.get_available_backups()
        with patch.object(library, "backup_library", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                library.run_backup_maintenance(**options)
        self.assertEqual(library.get_available_backups(), names)
        result = library.run_backup_maintenance(**options)
        self.assertFalse(result["errors"])
        self.assertEqual(len(result["removed"]), 6)
        self.assertEqual(manual.read_bytes(), self.original)
        self.assertEqual(protected.read_bytes(), self.original)
        self.assertEqual(bin_store.run_expiration(30)["removed"], [record["record_id"]])
        self.assertEqual(broken.read_bytes(), b"{")
        self.assertEqual(bin_store.list_records()[0][0]["paper"], self.papers[0])

    def test_invalid_library_rejected_without_rewriting(self):
        paper = self.papers[0]
        missing = paper.copy()
        del missing["status"]
        cases = [b"{", b"\xff", b"", None, {}, [None], [missing],
                 [paper, paper], [dict(paper, paper_id="bad")],
                 [dict(paper, publication_year="bad")], [dict(paper, tags=5)],
                 [dict(paper, reading_journal=[None])]]
        for value in cases:
            with self.subTest(value=value):
                data = value if isinstance(value, bytes) else json.dumps(value).encode()
                self.path.write_bytes(data)
                with self.assertRaises(ValueError):
                    library.load_papers()
                self.assertEqual(self.path.read_bytes(), data)

    def test_legacy_normalization_does_not_rewrite(self):
        old = dict(self.papers[0], publication_year="2025", status="completed")
        del old["paper_id"]
        data = json.dumps([old]).encode()
        self.path.write_bytes(data)
        paper, = library.load_papers()
        self.assertEqual((paper["publication_year"], paper["status"]), (2025, "read"))
        self.assertNotIn("paper_id", paper)
        self.assertEqual(self.path.read_bytes(), data)

    def test_interrupted_before_replacement(self):
        self.run_child("before", expected=76)
        self.assertEqual(self.path.read_bytes(), self.original)
        item, = library.inspect_interrupted_saves()["files"]
        self.assertEqual(item["category"], "Active Library")
        temp = self.root / item["location"]
        before = temp.read_bytes()
        result = self.run_child("cli", answers=["17"])
        self.assertIn(item["filename"], result.stdout)
        self.assertEqual(temp.read_bytes(), before)

    def test_interrupted_after_replacement(self):
        self.run_child("after", expected=76)
        self.assertEqual(library.load_papers(), [])
        name, = library.get_available_backups()
        self.assertEqual((self.root / "backups" / name).read_bytes(), self.original)
        self.assertFalse(library.inspect_interrupted_saves()["files"])

    def test_failed_move_retry_reuses_record(self):
        record = bin_store.create_record(self.papers[1])
        with patch.object(os, "replace", side_effect=OSError("locked")):
            with self.assertRaises(OSError):
                bin_store.move_to_recycle_bin(self.papers, record)
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertEqual(library.inspect_interrupted_saves()["files"], [])
        bin_store.move_to_recycle_bin(self.papers, record)
        self.assertEqual(bin_store.list_records(), ([record], []))
        self.assertEqual(library.load_papers(), self.papers)
        self.assertEqual(len(self.papers), 1)

    def test_old_backup_conflict_keeps_newer_notes(self):
        old = library.backup_library()
        self.papers[1]["notes"] = "New research"
        library.save_papers(self.papers)
        record = bin_store.create_record(self.papers[1])
        bin_store.move_to_recycle_bin(self.papers, record)
        index = library.get_available_backups().index(old.name) + 1
        self.run_child("cli", answers=["15", str(index), "yes", "", "17"])
        active = library.load_papers()
        self.assertEqual(active, json.loads(self.original))
        with self.assertRaises(ValueError):
            bin_store.restore_record(active, record, allow_duplicate=True)
        self.assertEqual(bin_store.list_records()[0][0]["paper"]["notes"], "New research")

    def test_stale_library_and_corrupt_record_block_move(self):
        record = bin_store.create_record(self.papers[0])
        with self.assertRaises(ValueError):
            bin_store.move_to_recycle_bin(self.papers[:1], record)
        bin_store.save_record(record)
        path = bin_store.validate_record(record)
        path.write_bytes(b"{")
        with self.assertRaises(ValueError):
            bin_store.move_to_recycle_bin(self.papers, record)
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertEqual(path.read_bytes(), b"{")

    def test_journal_snapshot_identity(self):
        paper = self.papers[0]
        fields = {key: "" for key in drafts.FIELDS["journal"]}
        first = drafts.save_draft(paper, "journal", fields, dict(fields, learned="A"))
        answers = dict(fields, learned="B")
        updated = drafts.save_draft(paper, "journal", fields, answers, first)
        self.assertEqual(updated["recovery_id"], first["recovery_id"])
        legacy = updated.copy()
        del legacy["recovery_id"]
        self.assertEqual(drafts.journal_recovery_id(legacy),
                         drafts.journal_recovery_id(json.loads(json.dumps(legacy))))
        drafts.delete_draft(updated)
        separate = drafts.save_draft(paper, "journal", fields, answers)
        self.assertNotEqual(updated["recovery_id"], separate["recovery_id"])

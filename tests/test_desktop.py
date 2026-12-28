import importlib.util
import unittest

import draft_recovery as drafts
import paper_library as library
import recycle_bin as bin_store
from recovery_case import RecoveryCase


@unittest.skipUnless(importlib.util.find_spec("PySide6"), "Requires requirements-gui.txt")
class DesktopRecoveryTests(RecoveryCase):
    def test_corrupt_library_in_both_interfaces(self):
        self.path.write_bytes(b"[null]")
        self.assertIn("Cannot open library", self.run_child("cli", expected=1).stderr)
        self.run_child("gui-invalid")
        self.assertEqual(self.path.read_bytes(), b"[null]")

    def test_repeated_journal_recovery_after_crash(self):
        fields = {key: "" for key in drafts.FIELDS["journal"]}
        draft = drafts.save_draft(self.papers[1], "journal", fields, dict(fields, learned="B"))
        self.run_child("gui-journal-crash", expected=76)
        self.assertEqual(drafts.list_drafts(), ([draft], []))
        saved = self.path.read_bytes()
        self.run_child("gui-journal-retry")
        self.assertEqual(self.path.read_bytes(), saved)
        journal = library.load_papers()[1]["reading_journal"]
        self.assertEqual([entry["learned"] for entry in journal], ["A", "B"])
        self.assertEqual(journal[-1]["recovery_id"], draft["recovery_id"])

    def test_round_trip_across_interfaces(self):
        draft = drafts.save_draft(self.papers[1], "notes", {"notes": "Second"},
                                  {"notes": "Pending"})
        self.run_child("cli", answers=["4", "2", "yes", "", "17"])
        self.assertEqual(library.load_papers(), self.papers[:1])
        self.run_child("gui-restore")
        self.assertEqual(library.load_papers(), self.papers)
        self.run_child("gui-move")
        self.assertEqual(library.load_papers(), self.papers[:1])
        self.run_child("cli", answers=["r", "1", "2", "yes", "", "17"])
        first, copy = library.load_papers()
        self.assertEqual(first, self.papers[0])
        original_id = self.papers[1]["paper_id"]
        self.assertNotEqual(copy["paper_id"], original_id)
        self.assertEqual(dict(copy, paper_id=original_id), self.papers[1])
        self.assertEqual(bin_store.list_records(), ([], []))
        self.assertEqual(drafts.list_drafts(), ([draft], []))
        self.assertEqual(self.pdf.read_bytes(), b"PDF preservation fixture")
        backups = library.get_available_backups()
        self.assertEqual(len(backups), 4)
        for name in backups:
            self.assertEqual(library.get_backup_metadata(name)["type"], "protected")

"""Disposable project for each recovery test. Never copy a user's research."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import paper_library as library


ROOT = Path(__file__).resolve().parents[1]


class RecoveryCase(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.enterContext(patch.object(library, "PROJECT_DIR", scratch.name))
        self.path = self.root / "papers.json"
        self.pdf = self.root / "sample.pdf"
        self.pdf.write_bytes(b"PDF preservation fixture")
        paper = {
            "title": "Same citation", "author": "Test", "publication_year": 2025,
            "status": "reading", "tags": ["AI"], "doi": "10.1234/test",
            "notes": "Caf\u00e9", "reading_journal": [{"timestamp": "2026", "learned": "A"}],
        }
        self.papers = [paper, dict(paper, notes="Second", pdf_path=self.pdf.name)]
        library.assign_missing_ids(self.papers)
        library.save_papers(self.papers)
        self.original = self.path.read_bytes()

    def run_child(self, action, *, answers=(), expected=0):
        for name in ("paper_library", "draft_recovery", "recycle_bin",
                     "main", "themes", "recycle_bin_view"):
            shutil.copyfile(ROOT / f"{name}.py", self.root / f"{name}.py")
        shutil.copyfile(ROOT / "tests" / "recovery_worker.py", self.root / "worker.py")
        if action.startswith("gui") and not (self.root / "assets").exists():
            shutil.copytree(ROOT / "assets", self.root / "assets")
        command = ["paper_library.py"] if action == "cli" else ["worker.py", action]
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8",
                   TEMP=str(self.root), TMP=str(self.root))
        result = subprocess.run(
            [sys.executable, "-B", *command], cwd=self.root, env=env,
            input="\n".join(answers) + "\n", capture_output=True,
            encoding="utf-8", timeout=30,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

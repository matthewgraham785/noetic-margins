"""Run only in the disposable copy made by RecoveryCase.run_child."""
import os
import sys
from pathlib import Path
from unittest.mock import patch


def interrupt(after):
    replace = os.replace

    def stop(source, destination):
        if Path(destination).name != "papers.json":
            return replace(source, destination)
        if after:
            replace(source, destination)
        os._exit(76)  # Deliberately bypass finally blocks in this child only.

    os.replace = stop


def desktop(action):
    import main
    import draft_recovery
    from PySide6.QtCore import QSettings, QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

    class LocalSettings(QSettings):
        def __init__(self, *args):
            super().__init__(str(Path.cwd() / "test.ini"), QSettings.IniFormat)

    main.QSettings = LocalSettings
    app = QApplication([])
    errors = []
    sys.excepthook = lambda kind, error, tb: errors.append(error)
    QMessageBox.information = lambda *args: None
    QMessageBox.warning = lambda *args: QMessageBox.Yes
    with patch.object(QMessageBox, "critical") as critical:
        window = main.MainWindow()
        window.show()
        app.processEvents()
        if action == "gui-invalid":
            assert critical.called and not window.papers
        elif action == "gui-restore":
            window.show_recycle_bin()
            page = window.recycle_page
            page.table.selectRow(0)
            assert page.restore_button.isEnabled()
            QTimer.singleShot(50, lambda: app.activeModalWidget().accept())
            page.restore_button.click()
        elif action == "gui-move":
            def move():
                dialog = app.activeModalWidget()
                next(b for b in dialog.findChildren(QPushButton)
                     if b.text() == "Move to Recycle Bin").click()

            QTimer.singleShot(50, move)
            window.open_paper_details(window.paper_order.index(1), 0)
        elif action in ("gui-journal-crash", "gui-journal-retry"):
            draft, = draft_recovery.list_drafts()[0]

            def save():
                dialog = app.activeModalWidget()
                next(b for b in dialog.findChildren(QPushButton)
                     if b.text() == "Save Recovered Research").click()
                dialog.reject()

            if action == "gui-journal-crash":
                interrupt(True)
            QTimer.singleShot(50, save)
            window.open_recovered_editor(window, draft)
        else:
            raise ValueError(action)
        assert not errors, errors
        if action != "gui-invalid":
            assert not critical.called, critical.call_args


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    if root != Path.cwd().resolve() or Path(__file__).name != "worker.py":
        raise SystemExit("Use unittest discovery, not this worker directly.")
    import paper_library as library
    if Path(library.PROJECT_DIR).resolve() != root:
        raise SystemExit("Unexpected library directory.")
    action = sys.argv[1]
    if action in ("before", "after"):
        interrupt(action == "after")
        library.save_papers([])
    else:
        desktop(action)

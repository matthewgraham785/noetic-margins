from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QMenu,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import recycle_bin

from themes import (
    get_library_stylesheet,
    get_form_stylesheet,
    get_interface_typography,
    get_tool_dialog_stylesheet,
)


class RecycleBinView(QFrame):
    paper_restored = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setObjectName("libraryWorkspace")

        self.papers = []
        self.records = []
        self.visible_records = []
        self.problems = []
        self.total_size = 0
        self.theme = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        header = QHBoxLayout()

        heading = QLabel("Recycle Bin")
        heading.setObjectName("libraryHeading")

        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.setMinimumHeight(36)

        header.addWidget(heading)
        header.addStretch()
        header.addWidget(self.refresh_button)

        layout.addLayout(header)

        self.summary = QLabel()
        self.summary.setObjectName("searchResultCount")
        self.summary.setWordWrap(True)

        layout.addWidget(self.summary)

        filters = QHBoxLayout()

        self.search = QLineEdit()
        self.search.setPlaceholderText(
            "Search recycled papers..."
        )
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(
            "Search recycled papers"
        )

        self.status_filter = QComboBox()
        self.status_filter.setAccessibleName(
            "Filter recycled papers by reading status"
        )

        self.status_filter.addItem("All Statuses", "all")
        self.status_filter.addItem("To Read", "to read")
        self.status_filter.addItem("Reading", "reading")
        self.status_filter.addItem("Completed", "read")

        self.clear_button = QPushButton("Clear All")

        filters.addWidget(self.search, 1)
        filters.addWidget(self.status_filter)
        filters.addWidget(self.clear_button)

        layout.addLayout(filters)

        self.splitter = QSplitter(
            Qt.Orientation.Vertical
        )
        self.splitter.setChildrenCollapsible(False)

        self.table = QTableWidget()
        self.table.setColumnCount(5)

        self.table.setHorizontalHeaderLabels([
            "Title",
            "Author",
            "Status",
            "Deleted",
            "PDF"
        ])

        self.table.setAccessibleName(
            "Recycled research papers"
        )

        self.table.verticalHeader().setVisible(False)

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        table_header = self.table.horizontalHeader()

        table_header.setSectionResizeMode(
            0, QHeaderView.ResizeMode.Interactive
        )

        self.table.setColumnWidth(0, 280)

        table_header.setSectionResizeMode(
            1, QHeaderView.ResizeMode.Interactive
        )

        self.table.setColumnWidth(1, 180)

        for column in (2, 3, 4):
            table_header.setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents
            )

        self.splitter.addWidget(self.table)

        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setTabChangesFocus(True)
        self.preview.setAccessibleName(
            "Recycled paper research preview"
        )

        self.preview.setPlaceholderText(
            "Select a recycled paper to preview its research."
        )

        self.splitter.addWidget(self.preview)

        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)

        layout.addWidget(self.splitter, 1)

        self.notice = QLabel()
        self.notice.setObjectName("searchResultCount")
        self.notice.setWordWrap(True)

        layout.addWidget(self.notice)

        controls = QHBoxLayout()

        self.problems_button = QPushButton(
            "Unreadable Records"
        )

        self.restore_copy_button = QPushButton(
            "Restore as Copy"
        )

        self.restore_button = QPushButton(
            "Restore Original"
        )

        layout.addWidget(self.problems_button)
        self.manage_button = QPushButton("Manage")
        self.manage_button.setAccessibleName(
            "Manage Recycle Bin"
        )

        self.manage_menu = QMenu(self.manage_button)

        self.delete_action = self.manage_menu.addAction(
            "Permanently Delete Selected"
        )

        self.manage_menu.addSeparator()

        self.empty_action = self.manage_menu.addAction(
            "Empty Recycle Bin"
        )

        self.delete_action.setEnabled(False)
        self.empty_action.setEnabled(False)

        self.delete_action.triggered.connect(
            self.permanently_delete_selected
        )

        self.empty_action.triggered.connect(
            self.empty_recycle_bin
        )

        self.manage_button.setMenu(self.manage_menu)

        header.insertWidget(2, self.manage_button)

        controls.addStretch()
        controls.addWidget(self.restore_copy_button)
        controls.addWidget(self.restore_button)

        layout.addLayout(controls)

        self.search.textChanged.connect(
            self.apply_filters
        )

        self.status_filter.currentIndexChanged.connect(
            self.apply_filters
        )

        self.clear_button.clicked.connect(
            self.clear_filters
        )

        self.refresh_button.clicked.connect(
            self.refresh
        )

        self.table.itemSelectionChanged.connect(
            self.update_preview
        )

        self.restore_button.clicked.connect(
            lambda: self.restore_selected(False)
        )

        self.restore_copy_button.clicked.connect(
            lambda: self.restore_selected(True)
        )

        self.problems_button.clicked.connect(
            self.show_problems
        )

        self.restore_button.setEnabled(False)
        self.restore_copy_button.setEnabled(False)
        self.problems_button.hide()

    def apply_theme(self, theme, scale):
        self.theme = theme

        self.setStyleSheet(
            get_form_stylesheet(theme)
            + get_library_stylesheet(theme)
            + get_interface_typography(scale)
        )

        self.table.verticalHeader().setDefaultSectionSize(
            max(38, round(38 * scale / 100))
        )

    def set_library(self, papers):
        self.papers = papers
        self.refresh()

    def refresh(self):
        try:
            records, problems = recycle_bin.list_records()

        except (
            OSError, ValueError, RecursionError
        ) as error:
            self.records = []
            self.problems = []
            self.total_size = 0
            self.apply_filters()

            QMessageBox.warning(
                self,
                "Unable to Open Recycle Bin",
                str(error)
            )
            return

        self.records = []
        self.problems = list(problems)
        self.total_size = 0

        for record in records:
            try:
                metadata = recycle_bin.get_record_metadata(
                    record
                )

            except (
                OSError, ValueError, RecursionError
            ) as error:
                self.problems.append(
                    (record["record_id"], str(error))
                )
                continue

            self.records.append((record, metadata))
            self.total_size += metadata["size"]

        self.problems_button.setVisible(
            bool(self.problems)
        )

        self.problems_button.setText(
            f"Unreadable Records ({len(self.problems)})"
        )

        self.apply_filters()

    def clear_filters(self):
        self.search.clear()
        self.status_filter.setCurrentIndex(0)
        self.search.setFocus()

    def format_size(self, size):
        if size < 1024:
            return f"{size} B"

        if size < 1024 ** 2:
            return f"{size / 1024:.1f} KB"

        if size < 1024 ** 3:
            return f"{size / 1024 ** 2:.1f} MB"

        return f"{size / 1024 ** 3:.2f} GB"

    def format_status(self, status):
        return {
            "to read": "To Read",
            "reading": "Reading",
            "read": "Completed",
            "completed": "Completed"
        }.get(status.strip().lower(), status)

    def apply_filters(self):
        query = self.search.text().strip().casefold()
        status = self.status_filter.currentData()

        self.table.setRowCount(0)
        self.visible_records = []

        for record, metadata in self.records:
            paper = record["paper"]

            paper_status = paper["status"].strip().lower()

            if paper_status == "completed":
                paper_status = "read"

            if status != "all" and paper_status != status:
                continue

            searchable = " ".join([
                paper.get("title") or "",
                paper.get("author") or "",
                paper.get("doi") or "",
                paper.get("notes") or "",
                " ".join(paper.get("tags", [])),
                str(paper.get("publication_year", ""))
            ]).casefold()

            if query and query not in searchable:
                continue

            self.visible_records.append(
                (record, metadata)
            )

        self.table.setRowCount(
            len(self.visible_records)
        )

        for row, (record, metadata) in enumerate(
            self.visible_records
        ):
            deleted = metadata["deleted_at"].astimezone()

            values = [
                metadata["title"],
                metadata["author"],
                self.format_status(metadata["status"]),
                deleted.strftime("%m/%d/%Y %I:%M %p"),
                metadata["pdf_status"]
            ]

            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setToolTip(str(value))

                self.table.setItem(row, column, item)

        self.summary.setText(
            f"Showing {len(self.visible_records)} "
            f"of {len(self.records)} recycled papers"
            f"    |    Storage: {self.format_size(self.total_size)}"
            f"    |    Unreadable: {len(self.problems)}"
        )

        self.update_preview()

    def selected_record(self):
        row = self.table.currentRow()

        if (
            row < 0
            or row >= len(self.visible_records)
            or not self.table.selectedItems()
        ):
            return None

        return self.visible_records[row]

    def update_preview(self):
        selected = self.selected_record()

        self.preview.clear()
        self.notice.clear()

        self.restore_button.setEnabled(False)
        self.restore_copy_button.setEnabled(False)
        self.delete_action.setEnabled(
            selected is not None
        )

        self.empty_action.setEnabled(
            bool(self.records)
        )

        if selected is None:
            if not self.records:
                self.notice.setText(
                    "No readable papers in the Recycle Bin."
                )

            elif not self.visible_records:
                self.notice.setText(
                    "No papers match the current filters."
                )

            return

        record, metadata = selected
        paper = record["paper"]

        sections = [
            paper["title"],
            f"Author: {paper['author']}",
            f"Publication Year: {paper['publication_year']}",
            f"Status: {self.format_status(paper['status'])}",
            f"PDF: {metadata['pdf_status']}",
            f"Tags: {', '.join(paper.get('tags', []))}",
            f"Journal Entries: {metadata['journal_entries']}",
            f"DOI: {paper.get('doi') or 'Not provided'}",
            f"Source: {paper.get('source_url') or 'Not provided'}"
        ]

        research_fields = [
            ("notes", "Personal Notes"),
            ("discovery_interest", "Discovery Interest"),
            ("discovery_expectations", "Discovery Expectations"),
            ("discovery_connection", "Discovery Connection"),
            ("research_problem", "Research Problem"),
            ("why_it_matters", "Why It Matters"),
            ("main_finding", "Main Finding"),
            ("connection_to_interests", "Connection to Interests"),
            ("future_research", "Future Research"),
            ("questions", "Research Questions"),
            ("ideas_sparked", "Ideas Sparked"),
            ("one_sentence_takeaway", "One-Sentence Takeaway")
        ]

        for key, label in research_fields:
            answer = paper.get(key)

            if answer:
                sections.append(
                    f"\n{label}\n{answer}"
                )

        for entry in paper.get("reading_journal", []):
            sections.append(
                f"\nJournal Entry: {entry['timestamp']}"
            )

            for key, answer in entry.items():
                if key not in (
                    "timestamp",
                    "recovery_id"
                ) and answer:
                    label = key.replace("_", " ").title()

                    sections.append(
                        f"{label}: {answer}"
                    )

        self.preview.setPlainText("\n".join(sections))

        try:
            details = recycle_bin.get_restore_details(
                self.papers,
                record
            )

        except (
            OSError, ValueError, TypeError, RecursionError
        ) as error:
            self.notice.setText(
                f"Cannot inspect this record: {error}"
            )
            return

        self.restore_button.setEnabled(
            details["can_restore_original"]
        )

        self.restore_copy_button.setEnabled(True)

        if details["existing"] is not None:
            self.notice.setText(
                "Conflict detected: This paper ID already exists. "
                "Only restoration as a separate copy is available."
            )

        elif details["duplicate"] is not None:
            self.notice.setText(
                "A possible duplicate exists in My Library."
            )

        elif metadata["pdf_status"] in (
            "Missing", "Unavailable"
        ):
            self.notice.setText(
                "The original PDF is unavailable. "
                "Its saved path will be preserved."
            )

        else:
            self.notice.setText(
                "Ready to restore."
            )

    def restore_selected(self, as_copy):
        selected = self.selected_record()

        if selected is None:
            return

        record, metadata = selected

        try:
            details = recycle_bin.get_restore_details(
                self.papers,
                record
            )

        except (
            OSError, ValueError, TypeError, RecursionError
        ) as error:
            QMessageBox.warning(
                self,
                "Cannot Restore Paper",
                str(error)
            )
            return

        if not as_copy and not details["can_restore_original"]:
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Restore Recycled Paper")
        dialog.resize(700, 500)

        if self.theme is not None:
            dialog.setStyleSheet(
                get_tool_dialog_stylesheet(self.theme)
            )

        layout = QVBoxLayout(dialog)

        heading = QLabel(record["paper"]["title"])
        heading.setTextFormat(Qt.TextFormat.PlainText)
        heading.setWordWrap(True)
        heading.setObjectName("toolHeading")

        layout.addWidget(heading)

        information = []

        if as_copy:
            information.append(
                "A separate copy will be created with a new "
                "permanent paper ID. Existing recovery drafts "
                "will remain associated with the original ID."
            )

        else:
            information.append(
                "The original permanent paper ID will be restored."
            )

        if details["duplicate"] is not None:
            duplicate = details["duplicate"]

            information.append(
                "Possible duplicate: "
                f"{duplicate['title']} "
                f"({duplicate['publication_year']})"
            )

        if details["pdf_status"] in (
            "Missing", "Unavailable"
        ):
            information.append(
                "The original PDF is unavailable. "
                "Its path will be preserved."
            )

        if details["existing"] is not None:
            information.append(
                "An active paper already has this ID. "
                "Its research will not be overwritten."
            )

            if details["differences"]:
                information.append("\nResearch comparison:")

                for key, values in details["differences"].items():
                    label = key.replace("_", " ").title()

                    information.append(
                        f"\n{label}\n"
                        f"Active:\n{values['active']}\n\n"
                        f"Recycled:\n{values['recycled']}"
                    )

            else:
                information.append(
                    "Both records contain identical research."
                )

        information.append(
            "A protected backup will be created if a saved "
            "library exists. The recycle bin record will be "
            "removed after successful restoration."
        )

        comparison = QPlainTextEdit()
        comparison.setReadOnly(True)
        comparison.setTabChangesFocus(True)
        comparison.setAccessibleName(
            "Restoration details and research comparison"
        )
        comparison.setPlainText("\n\n".join(information))

        layout.addWidget(comparison, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )

        confirm_button = buttons.button(
            QDialogButtonBox.StandardButton.Ok
        )

        confirm_button.setText(
            "Restore as Copy" if as_copy else "Restore Original"
        )

        confirm_button.setAutoDefault(False)

        buttons.button(
            QDialogButtonBox.StandardButton.Cancel
        ).setDefault(True)

        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)

        layout.addWidget(buttons)

        result = dialog.exec()
        dialog.deleteLater()

        if result != QDialog.DialogCode.Accepted:
            return

        try:
            outcome = recycle_bin.restore_record(
                self.papers,
                record,
                as_copy=as_copy,
                allow_duplicate=details["duplicate"] is not None
            )

        except (
            OSError, ValueError, TypeError, RecursionError
        ) as error:
            QMessageBox.critical(
                self,
                "Restoration Failed",
                str(error)
            )
            return

        self.paper_restored.emit()
        self.refresh()

        if outcome["warning"]:
            QMessageBox.warning(
                self,
                "Restoration Completed with Warning",
                outcome["warning"]
            )

        else:
            QMessageBox.information(
                self,
                "Paper Restored",
                "The paper has been restored to My Library."
            )

    def show_cleanup_result(self, result):
        removed = len(result["removed"])
        errors = result["errors"]

        self.refresh()

        if errors:
            QMessageBox.warning(
                self,
                "Cleanup Completed with Warnings",
                f"Records removed: {removed}\n\n"
                + "\n".join(errors[:5])
            )

        else:
            QMessageBox.information(
                self,
                "Recycle Bin Updated",
                f"Records permanently removed: {removed}"
            )

    def permanently_delete_selected(self):
        selected = self.selected_record()

        if selected is None:
            return

        record, metadata = selected

        answer = QMessageBox.warning(
            self,
            "Permanently Delete Paper",
            f'Permanently delete "{metadata["title"]}" '
            "from the Recycle Bin?\n\n"
            "The recycled research record will be removed.\n\n"
            "Original PDFs, recovery drafts and existing "
            "library backups will not be affected.\n\n"
            "This action cannot be undone from the Recycle Bin.",
            QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        result = recycle_bin.delete_records([record])

        self.show_cleanup_result(result)

    def empty_recycle_bin(self):
        try:
            records, problems = recycle_bin.list_records()

        except (
            OSError, ValueError, RecursionError
        ) as error:
            QMessageBox.warning(
                self,
                "Unable to Inspect Recycle Bin",
                str(error)
            )
            return

        if not records:
            QMessageBox.information(
                self,
                "Recycle Bin",
                "There are no readable records to remove."
            )
            return

        message = (
            f"Permanently remove all {len(records)} "
            "readable recycled papers?\n\n"
            "This includes papers hidden by search "
            "and status filters.\n\n"
            "Original PDFs, recovery drafts and library "
            "backups will not be affected.\n\n"
        )

        if problems:
            message += (
                f"{len(problems)} unreadable record(s) "
                "will be preserved.\n\n"
            )

        message += (
            "This action cannot be undone from the "
            "Recycle Bin.\n\n"
            "Type EMPTY to confirm:"
        )

        confirmation, accepted = QInputDialog.getText(
            self,
            "Empty Recycle Bin",
            message
        )

        if not accepted:
            return

        if confirmation.strip() != "EMPTY":
            QMessageBox.information(
                self,
                "Cleanup Canceled",
                "The confirmation did not match. "
                "No records were removed."
            )
            return

        result = recycle_bin.delete_records(records)

        self.show_cleanup_result(result)

    def show_problems(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Unreadable Records")
        dialog.resize(650, 400)

        if self.theme is not None:
            dialog.setStyleSheet(
                get_tool_dialog_stylesheet(self.theme)
            )

        layout = QVBoxLayout(dialog)

        details = QPlainTextEdit()
        details.setReadOnly(True)

        details.setPlainText(
            "\n\n".join(
                f"{filename}\n{error}"
                for filename, error in self.problems
            )
        )

        layout.addWidget(details)

        close = QPushButton("Close")
        close.clicked.connect(dialog.accept)

        layout.addWidget(close)

        dialog.exec()
        dialog.deleteLater()
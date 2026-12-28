import sys
import os
import draft_recovery
import recycle_bin
from recycle_bin_view import RecycleBinView
from PySide6.QtWidgets import QStyle
from PySide6.QtCore import QObject, QEvent
from datetime import datetime
from pathlib import Path
from html import escape
from PySide6.QtCore import QSize
from PySide6.QtGui import QFontDatabase, QIcon, QPixmap
from PySide6.QtWidgets import QMenu
from PySide6.QtCore import (
    Qt,
    QTimer,
    QPointF,
    Signal,
    QSettings,
    QSignalBlocker
)
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView

from PySide6.QtGui import (
    QColor,
    QFont,
    QKeySequence,
    QShortcut,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
)

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QGridLayout,
    QSizePolicy,
    QVBoxLayout,
    QFrame,
    QLabel,
    QPushButton,
    QDialog,
    QFormLayout,
    QKeySequenceEdit,
    QLineEdit,
    QSpinBox,
    QComboBox,
    QFileDialog,
    QTextEdit,
    QPlainTextEdit,
    QDialogButtonBox,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QTabWidget,
    QScrollArea,
    QSplitter,
    QStackedWidget,
)
from themes import (
    THEME_CHOICES,
    get_theme,
    get_library_stylesheet,
    get_dashboard_stylesheet,
    get_form_stylesheet,
    get_research_stylesheet,
    get_tool_dialog_stylesheet,
    get_message_box_stylesheet,
    get_sidebar_stylesheet,
    get_sidebar_wordmark,
    scaled_size,
    get_interface_typography,
    get_notebook_typography,
)

from paper_library import (
    normalize_doi,
    clean_pdf_path,
    load_papers,
    find_search_matches,
    save_chatgpt_export,
    backup_library,
    get_backup_metadata,
    run_backup_maintenance,
    get_retention_candidates,
    write_verified,
    inspect_interrupted_saves,
    format_interrupted_save_report,
    get_available_backups,
    load_backup,
    save_papers,
    find_duplicate_paper,
    get_paper_tags,
    assign_missing_ids,
    get_library_stats,
    get_currently_reading,
    get_recently_added,
    PROJECT_DIR,
    pdf_file_exists,
    extract_pdf_text,
    DISCOVERY_QUESTIONS,
    READING_QUESTIONS,
    REVIEW_QUESTIONS,
)

STATUS_LABELS = {
    "to read": "To Read",
    "reading": "Reading",
    "read": "Completed"
}


def format_reading_status(paper):
    status = paper.get("status", "")
    return STATUS_LABELS.get(status, status)

class ButtonKeyboardHandler(QObject):
    def eventFilter(self, watched, event):
        if (
            event.type() == QEvent.Type.KeyPress
            and isinstance(watched, QPushButton)
            and watched.hasFocus()
            and watched.isEnabled()
            and event.key() in (
                Qt.Key.Key_Return,
                Qt.Key.Key_Enter
            )
            and event.modifiers() in (
                Qt.KeyboardModifier.NoModifier,
                Qt.KeyboardModifier.KeypadModifier
            )
        ):
            if not event.isAutoRepeat():
                watched.click()

            return True

        return super().eventFilter(watched, event)

class ActiveMatchHighlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self.match = None

    def set_match(self, cursor):
        previous_match = self.match
        self.match = cursor

        if previous_match is not None:
            self.rehighlightBlock(previous_match.block())

        if cursor is not None:
            self.rehighlightBlock(cursor.block())

    def highlightBlock(self, text):
        if self.match is None:
            return

        if self.currentBlock() != self.match.block():
            return

        start = (
            self.match.selectionStart()
            - self.currentBlock().position()
        )

        length = (
            self.match.selectionEnd()
            - self.match.selectionStart()
        )

        text_format = QTextCharFormat()
        text_format.setFontWeight(QFont.Weight.Bold)

        self.setFormat(start, length, text_format)

def confirm_discard_changes(parent):
    answer = QMessageBox.warning(
        parent,
        "Unsaved Changes",
        "You have unsaved changes.\n\n"
        "Do you want to discard them?",
        QMessageBox.StandardButton.Discard |
        QMessageBox.StandardButton.Cancel,
        QMessageBox.StandardButton.Cancel
    )

    return answer == QMessageBox.StandardButton.Discard

class DraftTracker(QObject):
    def __init__(self, owner, paper, editor, inputs):
        super().__init__(owner)

        owner.drafts = self
        self.paper = paper
        self.editor = editor
        self.inputs = inputs
        self.previous = None
        self.warned = False

        self.idle = QTimer(self)
        self.limit = QTimer(self)

        for timer in (self.idle, self.limit):
            timer.setSingleShot(True)
            timer.timeout.connect(self.flush)

        self.reset()

        for field in inputs.values():
            field.textChanged.connect(self.changed)

        owner.installEventFilter(self)

    def values(self):
        return {
            key: field.toPlainText()
            for key, field in self.inputs.items()
        }

    def changed(self):
        self.idle.start(2000)

        if not self.limit.isActive():
            self.limit.start(15000)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Hide:
            self.flush()

        return False

    def reset(self):
        self.idle.stop()
        self.limit.stop()

        self.original = self.values()

        if self.previous is not None:
            try:
                draft_recovery.delete_draft(self.previous)

            except (OSError, ValueError, RecursionError) as error:
                self.warn("remove", error)

            self.previous = None

    def flush(self):
        self.idle.stop()
        self.limit.stop()

        answers = self.values()

        if answers == self.original:
            self.reset()
            return

        if self.previous and answers == self.previous["answers"]:
            return

        try:
            self.previous = draft_recovery.save_draft(
                self.paper,
                self.editor,
                self.original,
                answers,
                self.previous
            )

            self.warned = False

        except (OSError, ValueError, RecursionError) as error:
            self.warn("save", error)

    def warn(self, action, error):
        if self.warned:
            return

        self.warned = True

        box = QMessageBox(self.parent().window())
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Draft Recovery")

        box.setText(
            f"Could not {action} the {self.editor} recovery draft."
        )

        box.setInformativeText(
            "Check your work before closing. "
            "Normal saving is separate."
        )

        box.setDetailedText(str(error))
        box.show()

class ProtectedDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.has_unsaved_changes = None

    def reject(self):
        if (
            self.has_unsaved_changes is not None
            and self.has_unsaved_changes()
        ):
            if not confirm_discard_changes(self):
                return

        super().reject()

def create_adaptive_toolbar(
    primary_controls,
    secondary_controls,
    screen
):
    available_width = screen.availableGeometry().width()

    if available_width < 1100:
        toolbar = QVBoxLayout()
        toolbar.setSpacing(6)
    else:
        toolbar = QHBoxLayout()
        toolbar.setSpacing(12)

    toolbar.setContentsMargins(0, 0, 0, 0)

    toolbar.addLayout(primary_controls)
    toolbar.addLayout(secondary_controls)

    return toolbar

class FocusDialog(ProtectedDialog):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.settings = QSettings(
            "MG Design",
            "Noetic Margins"
        )

        self.focus_active = False
        self.focus_mode = None
        self.restoring_layout = False

        self.normal_geometry = None
        self.normal_state = None
        self.normal_splitter = None
        self.normal_tab = None
        self.normal_pdf_visible = False

    def setup_focus_workspace(
        self,
        layout,
        header_layout,
        title_label,
        splitter,
        tabs,
        notes_tab,
        paper,
        external_reader,
        update_pdf_visibility
    ):
        self.workspace_layout = layout
        self.header_layout = header_layout
        self.title_label = title_label
        self.reading_splitter = splitter
        self.notebook_tabs = tabs
        self.notes_tab = notes_tab
        self.paper = paper
        self.external_reader = external_reader
        self.update_pdf_visibility = update_pdf_visibility

        self.normal_tab_stylesheet = tabs.styleSheet()

        self.header_widgets = []

        for index in range(header_layout.count()):
            widget = header_layout.itemAt(index).widget()

            if widget is not None:
                self.header_widgets.append(widget)

        self.focus_button = QPushButton("Focus")
        self.focus_button.setMinimumHeight(34)
        self.focus_button.setAutoDefault(False)
        self.focus_button.setToolTip("Enter Focus Mode (F11)")

        self.focus_button.clicked.connect(
            self.toggle_focus
        )

        header_layout.insertWidget(
            2,
            self.focus_button
        )

        self.focus_toolbar = QWidget()

        toolbar_layout = QHBoxLayout(self.focus_toolbar)
        toolbar_layout.setContentsMargins(0, 0, 0, 0)
        toolbar_layout.setSpacing(12)

        self.focus_selector = QComboBox()
        self.focus_selector.setMinimumHeight(36)
        self.focus_selector.setAccessibleName("Focus Mode")

        self.focus_selector.addItem(
            "Reading Focus", "reading"
        )

        self.focus_selector.addItem(
            "Writing Focus", "writing"
        )

        self.focus_selector.addItem(
            "Research Focus", "research"
        )

        focus_controls = QHBoxLayout()
        focus_controls.setSpacing(12)

        focus_controls.addWidget(self.focus_selector)

        self.focus_save_status = QLabel()
        self.focus_save_status.setAccessibleName(
            "Research save status"
        )

        focus_controls.addWidget(self.focus_save_status)
        focus_controls.addStretch()

        workspace_controls = QHBoxLayout()
        workspace_controls.setSpacing(12)

        self.external_pdf_button = QPushButton(
            "Open Externally"
        )

        self.external_pdf_button.setMinimumHeight(36)
        self.external_pdf_button.setAutoDefault(False)

        self.external_pdf_button.clicked.connect(
            lambda: self.external_reader(self.paper)
        )

        workspace_controls.addWidget(
            self.external_pdf_button
        )

        self.text_size_label = QLabel("Text Size")

        workspace_controls.addWidget(
            self.text_size_label
        )

        self.focus_text_size = QSpinBox()
        self.focus_text_size.setRange(12, 28)
        self.focus_text_size.setSuffix(" px")
        self.focus_text_size.setMinimumHeight(36)
        self.focus_text_size.setAccessibleName(
            "Notebook text size"
        )

        workspace_controls.addWidget(
            self.focus_text_size
        )

        self.exit_focus_button = QPushButton("Exit Focus")
        self.exit_focus_button.setMinimumHeight(36)
        self.exit_focus_button.setAutoDefault(False)

        self.exit_focus_button.setToolTip(
            "Exit Focus Mode (F11 or Esc)"
        )

        self.exit_focus_button.clicked.connect(
            self.exit_focus
        )

        workspace_controls.addWidget(
            self.exit_focus_button
        )

        adaptive_controls = create_adaptive_toolbar(
            focus_controls,
            workspace_controls,
            self.screen()
        )

        toolbar_layout.addLayout(adaptive_controls)

        layout.insertWidget(2, self.focus_toolbar)

        self.focus_toolbar.hide()

        self.focus_selector.currentIndexChanged.connect(
            self.change_focus_mode
        )

        self.focus_text_size.valueChanged.connect(
            self.update_focus_text_size
        )

        self.focus_shortcut = QShortcut(
            QKeySequence("F11"),
            self
        )

        self.focus_shortcut.activated.connect(
            self.toggle_focus
        )

        self.focus_status_timer = QTimer(self)
        self.focus_status_timer.setInterval(300)

        self.focus_status_timer.timeout.connect(
            self.update_focus_status
        )

        self.refresh_focus_availability()

    def pdf_available(self):
        pdf_panel = self.reading_splitter.widget(0)

        return (
            pdf_panel is not None
            and pdf_panel.findChild(PdfViewer) is not None
        )

    def refresh_focus_availability(self):
        available = self.pdf_available()

        for index in [0, 2]:
            item = self.focus_selector.model().item(index)
            item.setEnabled(available)

        self.external_pdf_button.setEnabled(available)

        if self.focus_active and not available:
            self.apply_focus_mode("writing")

    def toggle_focus(self):
        if self.focus_active:
            self.exit_focus()
        else:
            self.enter_focus()

    def preserve_pdf_page(self):
        viewer = self.reading_splitter.widget(0).findChild(
            PdfViewer
        )

        if viewer is None or not viewer.isVisible():
            return

        navigator = viewer.pageNavigator()
        page = navigator.currentPage()

        def restore_page():
            if (
                viewer.isVisible()
                and navigator.currentPage() != page
            ):
                navigator.jump(page, QPointF())

        QTimer.singleShot(0, viewer, restore_page)

    def enter_focus(self):
        if self.focus_active:
            return
        
        self.preserve_pdf_page()
        self.normal_geometry = self.saveGeometry()
        self.normal_state = self.windowState()

        self.normal_splitter = (
            self.reading_splitter.saveState()
        )

        self.normal_tab = self.notebook_tabs.currentIndex()

        self.normal_pdf_visible = (
            not self.reading_splitter.widget(0).isHidden()
        )

        self.focus_active = True

        for widget in self.header_widgets:
            widget.hide()

        self.focus_button.hide()
        self.focus_toolbar.show()

        preferred_mode = self.settings.value(
            "focus/preferred_mode",
            "research",
            type=str
        )

        if preferred_mode not in (
            "reading",
            "writing",
            "research"
        ):
            preferred_mode = "research"

        if not self.pdf_available():
            preferred_mode = "writing"

        self.showFullScreen()

        self.apply_focus_mode(preferred_mode)

        self.update_focus_status()
        self.focus_status_timer.start()

    def change_focus_mode(self):
        if not self.focus_active:
            return
        
        self.preserve_pdf_page()
        mode = self.focus_selector.currentData()

        if mode is None:
            return

        if mode != "writing" and not self.pdf_available():
            return

        self.settings.setValue(
            "focus/preferred_mode",
            mode
        )

        self.apply_focus_mode(mode)

    def apply_focus_mode(self, mode):
        if not self.focus_active:
            return

        if not self.pdf_available():
            mode = "writing"

        self.focus_mode = mode
        self.restoring_layout = True

        try:
            index = self.focus_selector.findData(mode)

            with QSignalBlocker(self.focus_selector):
                self.focus_selector.setCurrentIndex(index)

            pdf_panel = self.reading_splitter.widget(0)

            show_pdf = mode in ("reading", "research")
            show_notebook = mode in ("writing", "research")

            self.external_pdf_button.setVisible(show_pdf)
            self.text_size_label.setVisible(show_notebook)
            self.focus_text_size.setVisible(show_notebook)

            if show_pdf:
                pdf_panel.show()

            if show_notebook:
                self.notebook_tabs.show()

            if not show_pdf:
                pdf_panel.hide()

            if not show_notebook:
                self.notebook_tabs.hide()

            if mode == "writing":
                self.update_writing_margins()
            else:
                self.reading_splitter.setContentsMargins(
                    0, 0, 0, 0
                )

            if mode == "research":
                saved_state = self.settings.value(
                    "focus/research_splitter"
                )

                restored = False

                if saved_state is not None:
                    restored = (
                        self.reading_splitter.restoreState(
                            saved_state
                        )
                    )

                if not restored:
                    self.reading_splitter.setSizes(
                        [700, 500]
                    )

            if show_notebook:
                size = self.settings.value(
                    f"focus/{mode}_text_size",
                    16,
                    type=int
                )

                with QSignalBlocker(self.focus_text_size):
                    self.focus_text_size.setValue(size)

                self.apply_notebook_font(
                    self.focus_text_size.value()
                )

            self.update_focus_status()

        finally:
            self.restoring_layout = False

    def update_writing_margins(self):
        available_width = self.reading_splitter.width()

        margin = max(
            0,
            (available_width - 950) // 2
        )

        self.reading_splitter.setContentsMargins(
            margin, 0, margin, 0
        )

    def apply_notebook_font(self, size):
        self.notebook_tabs.setStyleSheet(
            self.normal_tab_stylesheet
            + f"""
                QTextEdit, QPlainTextEdit {{
                    font-size: {size}px;
                }}
            """
        )

    def update_focus_text_size(self, size):
        if not self.focus_active:
            return

        if self.focus_mode not in ("writing", "research"):
            return

        self.settings.setValue(
            f"focus/{self.focus_mode}_text_size",
            size
        )

        self.apply_notebook_font(size)

    def update_focus_status(self):
        if not self.focus_active:
            return

        notes_status = self.notes_tab.save_status.text()

        if notes_status == "Save failed":
            status = "Notes: Save failed"
        elif notes_status == "Saving...":
            status = "Notes: Saving..."
        elif self.has_unsaved_changes():
            status = "Unsaved changes"
        else:
            status = "Saved"

        self.focus_save_status.setText(status)

    def exit_focus(self):
        if not self.focus_active:
            return
        
        self.preserve_pdf_page()
        self.focus_status_timer.stop()

        self.restoring_layout = True

        try:
            self.focus_active = False
            self.focus_mode = None

            self.focus_toolbar.hide()

            self.reading_splitter.setContentsMargins(
                0, 0, 0, 0
            )

            self.notebook_tabs.setStyleSheet(
                self.normal_tab_stylesheet
            )

            self.notebook_tabs.show()

            for widget in self.header_widgets:
                widget.show()

            self.focus_button.show()

            self.setWindowState(self.normal_state)
            self.restoreGeometry(self.normal_geometry)

            self.update_pdf_visibility(
                self.normal_pdf_visible
            )

            if self.normal_splitter is not None:
                self.reading_splitter.restoreState(
                    self.normal_splitter
                )

            if self.normal_tab is not None:
                self.notebook_tabs.setCurrentIndex(
                    self.normal_tab
                )

        finally:
            self.restoring_layout = False

    def resizeEvent(self, event):
        super().resizeEvent(event)

        if self.focus_active and self.focus_mode == "writing":
            QTimer.singleShot(
                0,
                self,
                self.update_writing_margins
            )

    def keyPressEvent(self, event):
        if (
            event.key() == Qt.Key.Key_Escape
            and self.focus_active
        ):
            self.exit_focus()
            event.accept()
            return

        super().keyPressEvent(event)

class PdfViewer(QPdfView):
    resized = Signal()
    first_shown = Signal()

    def showEvent(self, event):
        super().showEvent(event)

        if not getattr(self, "_opened", False):
            self._opened = True
            QTimer.singleShot(0, self, self.first_shown.emit)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resized.emit()

class AdaptiveControlGrid(QWidget):
    def __init__(
        self,
        controls,
        preferred_columns=4,
        spacing=10
    ):
        super().__init__()

        self.controls = controls
        self.preferred_columns = preferred_columns
        self.spacing = spacing
        self.current_columns = 0

        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(spacing)

        self.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Preferred
        )

        self.refresh_layout()

    def minimumSizeHint(self):
        return QSize(
            0,
            self.grid.minimumSize().height()
        )

    def calculate_columns(self):
        available_width = self.width()

        if available_width <= 0:
            return 1

        widths = [
            max(
                control.minimumWidth(),
                control.minimumSizeHint().width(),
                control.sizeHint().width()
            )
            for control in self.controls
        ]

        if not widths:
            return 1

        if self.preferred_columns == 4:
            choices = [4, 2, 1]
        elif self.preferred_columns == 3:
            choices = [3, 1]
        else:
            choices = [2, 1]

        for columns in choices:
            required_width = (
                max(widths) * columns
                + self.spacing * (columns - 1)
            )

            if available_width >= required_width:
                return columns

        return 1

    def refresh_layout(self):
        for control in self.controls:
            control.setMinimumHeight(
                control.minimumSizeHint().height()
            )

        columns = self.calculate_columns()

        if columns == self.current_columns:
            self.updateGeometry()
            return

        self.current_columns = columns

        while self.grid.count():
            self.grid.takeAt(0)

        for column in range(self.preferred_columns):
            self.grid.setColumnStretch(column, 0)

        for index, control in enumerate(self.controls):
            row = index // columns
            column = index % columns

            self.grid.addWidget(
                control,
                row,
                column
            )

        for column in range(columns):
            self.grid.setColumnStretch(column, 1)

        self.grid.invalidate()
        self.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh_layout()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_layout()


class DashboardScrollArea(QScrollArea):
    def __init__(self):
        super().__init__()

        self.dashboard_columns = None
        self.interface_scale = 100

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_dashboard_layout()

    def update_dashboard_layout(self):
        if self.dashboard_columns is None:
            return

        available_width = self.viewport().width()

        minimum_width = scaled_size(
            850,
            self.interface_scale
        )

        if available_width < minimum_width:
            direction = QHBoxLayout.Direction.TopToBottom
            reading_stretch = 0
            recent_stretch = 0
        else:
            direction = QHBoxLayout.Direction.LeftToRight
            reading_stretch = 65
            recent_stretch = 35

        self.dashboard_columns.setDirection(direction)

        self.dashboard_columns.setStretch(
            0, reading_stretch
        )

        self.dashboard_columns.setStretch(
            1, recent_stretch
        )


class LibrarySplitter(QSplitter):
    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)

        self.interface_scale = 100

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_orientation()

    def update_orientation(self):
        minimum_width = scaled_size(
            850,
            self.interface_scale
        )

        if self.width() < minimum_width:
            direction = Qt.Orientation.Vertical
        else:
            direction = Qt.Orientation.Horizontal

        if self.orientation() != direction:
            self.setOrientation(direction)

            if direction == Qt.Orientation.Horizontal:
                self.setSizes([650, 350])
            else:
                self.setSizes([400, 300])

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Noetic Margins")
        self.resize(1200, 800)

        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)

        self.main_layout = QHBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(250)

        self.sidebar_layout = QVBoxLayout(self.sidebar)
        self.sidebar_layout.setContentsMargins(16, 24, 16, 16)
        self.sidebar_layout.setSpacing(12)

        self.brand_label = QLabel()
        self.brand_label.setObjectName("brandLabel")
        self.sidebar_layout.addWidget(self.brand_label)

        self.add_paper_button = QPushButton("+ Add Paper")
        self.add_paper_button.setObjectName("addPaperButton")
        self.add_paper_button.setMinimumHeight(42)

        self.add_paper_button.clicked.connect(
            lambda: self.open_paper_form()
        )

        self.sidebar_layout.addWidget(self.add_paper_button)

        self.dashboard_button = QPushButton("Dashboard")
        self.library_button = QPushButton("My Library")

        for button in [
            self.dashboard_button,
            self.library_button
        ]:
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setMinimumHeight(42)
            self.sidebar_layout.addWidget(button)

        self.dashboard_button.clicked.connect(
            self.show_dashboard
        )

        self.library_button.clicked.connect(
            self.show_library
        )

        self.recycle_button = QPushButton("Recycle Bin")
        self.recycle_button.setCheckable(True)
        self.recycle_button.setAutoExclusive(True)
        self.recycle_button.setMinimumHeight(42)

        self.recycle_button.clicked.connect(
            self.show_recycle_bin
        )

        self.sidebar_layout.addWidget(
            self.recycle_button
        )

        self.export_button = QPushButton("Export for ChatGPT")
        self.export_button.setMinimumHeight(42)

        self.export_button.clicked.connect(
            self.open_export_dialog
        )

        self.sidebar_layout.addWidget(self.export_button)

        self.backup_button = QPushButton("Backup && Restore")
        self.backup_button.setMinimumHeight(42)

        self.backup_button.clicked.connect(
            self.open_backup_dialog
        )

        self.sidebar_layout.addWidget(self.backup_button)
        self.sidebar_layout.addStretch()

        self.settings_button = QPushButton("Settings")
        self.settings_button.setMinimumHeight(42)

        self.settings_button.clicked.connect(
            self.open_settings_dialog
        )

        self.sidebar_layout.addWidget(
            self.settings_button
        )

        self.shortcuts_button = QPushButton("Shortcuts")
        self.shortcuts_button.setMinimumHeight(42)

        self.shortcuts_button.clicked.connect(
            self.open_shortcuts
        )

        self.sidebar_layout.addWidget(self.shortcuts_button)

        self.about_button = QPushButton("About")
        self.about_button.setMinimumHeight(42)

        self.about_button.clicked.connect(
            lambda: self.open_about_dialog(self)
        )

        self.sidebar_layout.addWidget(self.about_button)

        self.main_layout.addWidget(self.sidebar)

        self.workspace = QFrame()
        self.workspace.setObjectName("libraryWorkspace")
        self.workspace_layout = QVBoxLayout(self.workspace)
        self.workspace_layout.setContentsMargins(24, 24, 24, 24)
        self.workspace_layout.setSpacing(16)

        self.library_heading = QLabel("My Library")
        self.library_heading.setObjectName("libraryHeading")

        library_header = QHBoxLayout()

        library_header.addWidget(self.library_heading)
        library_header.addStretch()

        self.preview_toggle = QPushButton("Hide Preview")
        self.preview_toggle.setMinimumHeight(36)

        library_header.addWidget(self.preview_toggle)

        self.workspace_layout.addLayout(library_header)

        self.library_search = QLineEdit()
        self.library_search.setPlaceholderText(
            "Search papers, notes, tags, and PDF text..."
        )
        self.library_search.setClearButtonEnabled(True)
        self.library_search.setMinimumHeight(38)

        self.library_search.textChanged.connect(
            self.search_library
        )

        self.workspace_layout.addWidget(self.library_search)

        self.status_filter = QComboBox()
        self.status_filter.addItem("All Statuses", None)

        for value, label in STATUS_LABELS.items():
            self.status_filter.addItem(label, value)

        self.tag_filter = QComboBox()
        self.tag_filter.addItem("All Tags", None)

        self.year_filter = QComboBox()
        self.year_filter.addItem("All Years", None)

        self.library_search.setAccessibleName("Search papers")
        self.status_filter.setAccessibleName("Filter by reading status")
        self.tag_filter.setAccessibleName("Filter by tag")
        self.year_filter.setAccessibleName("Filter by publication year")

        self.clear_filters_button = QPushButton("Clear All")
        self.clear_filters_button.setMinimumHeight(36)

        for dropdown in [
            self.status_filter,
            self.tag_filter,
            self.year_filter
        ]:
            dropdown.setMinimumHeight(36)
            dropdown.setMinimumWidth(120)

            dropdown.currentIndexChanged.connect(
                self.search_library
            )

        self.clear_filters_button.clicked.connect(
            self.clear_library_filters
        )

        self.library_filter_grid = AdaptiveControlGrid(
            [
                self.status_filter,
                self.tag_filter,
                self.year_filter,
                self.clear_filters_button
            ],
            preferred_columns=4,
            spacing=10
        )

        self.workspace_layout.addWidget(
            self.library_filter_grid
        )

        self.search_result_count = QLabel()

        self.search_result_count.setObjectName("searchResultCount")

        self.workspace_layout.addWidget(self.search_result_count)

        self.library_table = QTableWidget()
        self.library_table.setAccessibleName("Paper library")
        self.library_table.setColumnCount(5)

        self.library_table.setAlternatingRowColors(True)

        self.library_table.setHorizontalHeaderLabels([
            "Title",
            "Author",
            "Year",
            "Status",
            "Matched In"
        ])

        self.library_table.verticalHeader().setVisible(False)

        self.library_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.library_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.sort_column = None
        self.sort_descending = False

        header = self.library_table.horizontalHeader()

        header.setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )

        header.setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )

        header.setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents
        )

        header.setSectionResizeMode(
            3, QHeaderView.ResizeMode.Fixed
        )
        self.library_table.ensurePolished()
        status_width = self.library_table.fontMetrics().horizontalAdvance(
            "Completed"
        ) + 32

        self.library_table.setColumnWidth(3, status_width)

        header.setSectionResizeMode(
            4, QHeaderView.ResizeMode.Interactive
        )

        self.library_table.setColumnWidth(4, 200)

        header.setSectionsClickable(True)
        header.setSortIndicatorShown(False)
        header.sectionClicked.connect(self.sort_library)

        self.library_table.setTabKeyNavigation(False)

        self.library_table.cellActivated.connect(
            self.open_paper_details
        )
        self.papers = []
        self.paper_order = []

        self.setup_library_preview()

        self.dashboard_page = DashboardScrollArea()
        self.dashboard_page.setWidgetResizable(True)


        self.workspace_stack = QStackedWidget()
        self.workspace_stack.addWidget(self.dashboard_page)
        self.workspace_stack.addWidget(self.workspace)
        self.recycle_page = RecycleBinView()

        self.recycle_page.paper_restored.connect(
            self.refresh_library
        )

        self.workspace_stack.addWidget(
            self.recycle_page
        )

        self.main_layout.addWidget(self.workspace_stack, 1)

        self.setup_theme_selector()
        self.refresh_library()
        self.show_dashboard()

        self.setup_shortcuts()

        self.recovery_button = QPushButton()
        self.recovery_button.setAccessibleName(
            "Review available recovery drafts"
        )

        self.recovery_button.clicked.connect(
            self.open_recovery_dialog
        )

        self.statusBar().setSizeGripEnabled(False)

        self.statusBar().addPermanentWidget(
            self.recovery_button, 1
        )

        self.refresh_recovery_notification()
        QTimer.singleShot(
            500,
            self.check_interrupted_saves
        )

        self.backup_timer = QTimer(self)
        self.backup_timer.setSingleShot(True)

        self.backup_timer.timeout.connect(
            self.run_scheduled_backup
        )

        self.backup_timer.start(30 * 60 * 1000)

    def get_backup_preferences(self):
        automatic_limit = self.settings.value(
            "backups/automatic_limit",
            30,
            type=int
        )

        scheduled_limit = self.settings.value(
            "backups/scheduled_limit",
            20,
            type=int
        )

        raw_cleanup = self.settings.value(
            "backups/cleanup_enabled", False
        )

        cleanup_enabled = (
            raw_cleanup is True
            or (
                isinstance(raw_cleanup, str)
                and raw_cleanup == "true"
            )
        )

        if not 1 <= automatic_limit <= 1000:
            automatic_limit = 30
            cleanup_enabled = False

        if not 1 <= scheduled_limit <= 1000:
            scheduled_limit = 20
            cleanup_enabled = False

        return {
            "cleanup_enabled": cleanup_enabled,
            "automatic_limit": automatic_limit,
            "scheduled_limit": scheduled_limit
        }

    def run_scheduled_backup(self):
        if QApplication.activeModalWidget() is not None:
            self.backup_timer.start(60000)
            return

        try:
            preferences = self.get_backup_preferences()

            result = run_backup_maintenance(
                **preferences
            )

            if result["errors"]:
                self.show_backup_warning(
                    "The scheduled backup was created, "
                    "but cleanup encountered a problem.\n\n"
                    + "\n".join(result["errors"][:5])
                )
            if not result["errors"]:
                self.run_recycle_maintenance()

        except (OSError, ValueError, TypeError, RecursionError) as error:
            self.show_backup_warning(
                "Scheduled backup could not be completed.\n\n"
                f"{error}"
            )

        finally:
            self.backup_timer.start(30 * 60 * 1000)

    def get_recycle_retention(self):
        value = self.settings.value(
            "recycle_bin/retention_days",
            0
        )

        if type(value) is int:
            days = value

        elif (
            isinstance(value, str)
            and value in {
                str(day)
                for day in recycle_bin.RETENTION_DAYS
            }
        ):
            days = int(value)

        else:
            return 0

        if days not in recycle_bin.RETENTION_DAYS:
            return 0

        return days

    def run_recycle_maintenance(self):
        days = self.get_recycle_retention()

        if days == 0:
            return

        try:
            result = recycle_bin.run_expiration(days)

            if result["removed"]:
                self.recycle_page.refresh()

            if result["errors"]:
                self.show_backup_warning(
                    "Recycle Bin maintenance encountered "
                    "a problem.\n\n"
                    + "\n".join(result["errors"][:5])
                )

        except (
            OSError, ValueError, RecursionError
        ) as error:
            self.show_backup_warning(
                "Recycle Bin maintenance could not "
                f"be completed.\n\n{error}"
            )

    def check_interrupted_saves(self):
        report = inspect_interrupted_saves()

        if not report["files"] and not report["errors"]:
            return

        warning = QMessageBox(self)

        warning.setAttribute(
            Qt.WidgetAttribute.WA_DeleteOnClose
        )

        warning.setIcon(QMessageBox.Icon.Warning)

        warning.setWindowTitle(
            "Interrupted Save Inspection"
        )

        warning.setText(
            "Possible interrupted saves were detected."
        )

        warning.setInformativeText(
            f"Temporary files found: {len(report['files'])}\n"
            f"Older files: {report['older_count']}\n\n"
            "Your saved research has not been replaced. "
            "Temporary files have been preserved.\n\n"
            "Select Show Details to review the findings."
        )

        warning.setDetailedText(
            format_interrupted_save_report(report)
        )

        warning.setStandardButtons(
            QMessageBox.StandardButton.Ok
        )

        warning.setWindowModality(
            Qt.WindowModality.NonModal
        )

        warning.show()

    def show_backup_warning(self, message):
        warning = QMessageBox(self)

        warning.setAttribute(
            Qt.WidgetAttribute.WA_DeleteOnClose
        )

        warning.setIcon(QMessageBox.Icon.Warning)
        warning.setWindowTitle("Backup Maintenance")
        warning.setText(message)

        warning.setInformativeText(
            "You can continue working. "
            "Review Backup & Restore when convenient."
        )

        warning.setWindowModality(
            Qt.WindowModality.NonModal
        )

        warning.show()

    def shortcut_error(self, draft):
        allowed = {"Ctrl+,"}

        for key in "BDEGHJKLMNORTUW123456789":
            allowed.add(f"Ctrl+{key}")
            allowed.add(f"Ctrl+Shift+{key}")

        used = {}

        for action, keys in draft.items():
            label = self.main_shortcuts[action].whatsThis()

            if not isinstance(keys, str) or keys not in allowed:
                return action, (
                    f"{label}: unsupported or reserved shortcut. "
                    "Use Ctrl or Ctrl+Shift with B D E G H J K L M N O R T U W "
                    "or 1-9, or use Ctrl+comma."
                )

            if keys in used:
                return action, (
                    f"{keys} is assigned to both "
                    f"{used[keys]} and {label}."
                )

            used[keys] = label

        return None

    def setup_shortcuts(self):
        bindings = [
            ("add", "Ctrl+N", self.open_paper_form, True, "Add Paper"),
            ("export", "Ctrl+E", self.open_export_dialog, True, "Export for ChatGPT"),
            ("sidebar", "Ctrl+B", self.toggle_sidebar, True, "Toggle Sidebar"),
            ("search", "Ctrl+K", self.focus_library_search, False, "Search My Library"),
            ("settings", "Ctrl+,", self.open_settings_dialog, False, "Settings"),
            ("help", "F1", self.open_shortcuts, False, "Keyboard Shortcuts"),
        ]

        self.main_shortcuts = {}
        self.editing_shortcuts = []
        self.shortcut_defaults = {}

        for action, keys, callback, protect, label in bindings:
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.activated.connect(callback)
            shortcut.setWhatsThis(label)

            self.main_shortcuts[action] = shortcut

            if action != "help":
                self.shortcut_defaults[action] = keys

            if protect:
                self.editing_shortcuts.append(shortcut)

        saved = {
            action: self.settings.value(
                f"shortcuts/{action}", default
            )
            for action, default in self.shortcut_defaults.items()
        }

        if not self.shortcut_error(saved):
            for action, keys in saved.items():
                self.main_shortcuts[action].setKey(
                    QKeySequence(keys)
                )

        app = QApplication.instance()
        app.focusChanged.connect(self.update_shortcuts)
        self.update_shortcuts(None, app.focusWidget())

    def update_shortcuts(self, previous, current):
        editing = isinstance(
            current, (QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox)
        ) and not current.isReadOnly()

        for shortcut in self.editing_shortcuts:
            shortcut.setEnabled(not editing)

    def focus_library_search(self):
        self.show_library()
        self.library_search.setFocus()
        self.library_search.selectAll()

    def setup_theme_selector(self):
        self.settings = QSettings("MG Design", "Noetic Margins")

        self.appearance_label = QLabel("Appearance")
        self.appearance_label.setObjectName("appearanceLabel")

        self.theme_selector = QComboBox()
        self.theme_selector.setMinimumHeight(38)
        self.theme_selector.setAccessibleName("Appearance")

        for label, key, _ in THEME_CHOICES:
            self.theme_selector.addItem(label, key)

        self.sidebar_layout.addWidget(self.appearance_label)
        self.sidebar_layout.addWidget(self.theme_selector)

        preference = self.settings.value(
            "appearance/theme",
            "system",
            type=str
        )

        index = self.theme_selector.findData(preference)
        self.theme_selector.setCurrentIndex(max(0, index))

        self.theme_selector.currentIndexChanged.connect(
            self.change_theme
        )

        hints = QApplication.styleHints()

        hints.colorSchemeChanged.connect(
            self.system_theme_changed
        )

        hints.accessibility().contrastPreferenceChanged.connect(
            self.system_theme_changed
        )

        self.setup_sidebar_controls()
        self.apply_theme()

    def load_sidebar_fonts(self):
        font_folder = Path(__file__).parent / "assets" / "fonts"

        for filename in [
            "Orbitron.ttf",
            "SourceSerif4.ttf",
            "SourceSerif4-Italic.ttf"
        ]:
            font_path = font_folder / filename

            if font_path.is_file():
                QFontDatabase.addApplicationFont(str(font_path))

    def get_sidebar_icon(self, name, color="#F2F4F5"):

        icon_path = (
            Path(__file__).parent
            / "assets"
            / "icons"
            / f"{name}.svg"
        )

        if not icon_path.is_file():
            if name == "trash-2":
                return self.style().standardIcon(
                    QStyle.StandardPixmap.SP_TrashIcon
                )

            return QIcon()

        svg = icon_path.read_text(encoding="utf-8")
        svg = svg.replace("currentColor", color)

        pixmap = QPixmap()
        pixmap.loadFromData(svg.encode("utf-8"), "SVG")

        return QIcon(pixmap)

    def setup_sidebar_controls(self):
        self.load_sidebar_fonts()

        logo_path = (
            Path(__file__).parent
            / "assets"
            / "icons"
            / "noetic-margins.svg"
        )

        self.brand_icon = QIcon(str(logo_path))
        QApplication.setWindowIcon(
            QIcon(str(logo_path.with_suffix(".ico")))
        )

        self.sidebar_collapsed = self.settings.value(
            "sidebar/collapsed",
            False,
            type=bool
        )

        self.sidebar_buttons = [
            (self.add_paper_button, "Add Paper", "plus"),
            (self.dashboard_button, "Dashboard", "layout-dashboard"),
            (self.library_button, "My Library", "library"),
            (self.recycle_button, "Recycle Bin", "trash-2"),
            (self.export_button, "Export for ChatGPT", "file-output"),
            (self.backup_button, "Backup && Restore", "database-backup"),
            (self.settings_button, "Settings", "settings"),
            (self.shortcuts_button, "Shortcuts", "keyboard"),
            (self.about_button, "About", "info")
        ]

        for button, label, icon_name in self.sidebar_buttons:
            color = (
                "#031D30"
                if button == self.add_paper_button
                else "#F2F4F5"
            )

            button.setIcon(
                self.get_sidebar_icon(icon_name, color)
            )
            button.setIconSize(QSize(20, 20))
            button.setAccessibleName(label.replace("&&", "&"))
            button.setToolTip(label.replace("&&", "&"))

        self.sidebar_toggle = QPushButton()
        self.sidebar_toggle.setObjectName("sidebarToggle")
        self.sidebar_toggle.setMinimumHeight(36)
        self.sidebar_toggle.setIconSize(QSize(20, 20))
        self.sidebar_toggle.clicked.connect(self.toggle_sidebar)

        self.sidebar_layout.insertWidget(1, self.sidebar_toggle)

        self.workspace_section = QLabel("WORKSPACE")
        self.workspace_section.setObjectName("sidebarSection")

        self.sidebar_layout.insertWidget(
            self.sidebar_layout.indexOf(self.dashboard_button),
            self.workspace_section
        )

        self.tools_section = QLabel("TOOLS")
        self.tools_section.setObjectName("sidebarSection")

        self.sidebar_layout.insertWidget(
            self.sidebar_layout.indexOf(self.export_button),
            self.tools_section
        )

        self.appearance_button = QPushButton()
        self.appearance_button.setMinimumHeight(42)
        self.appearance_button.setIconSize(QSize(20, 20))
        self.appearance_button.setIcon(
            self.get_sidebar_icon("palette")
        )
        self.appearance_button.setAccessibleName("Appearance")
        self.appearance_button.setToolTip("Appearance")
        self.appearance_button.clicked.connect(
            self.open_appearance_menu
        )

        self.sidebar_layout.addWidget(self.appearance_button)

    def open_appearance_menu(self):
        menu = QMenu(self.sidebar)

        choices = THEME_CHOICES

        theme = get_theme(self.theme_selector.currentData())

        for label, value, icon_name in choices:
            action = menu.addAction(
                self.get_sidebar_icon(icon_name, theme["text"]),
                label
            )

            action.setCheckable(True)
            action.setChecked(
                self.theme_selector.currentData() == value
            )
            action.setData(value)

        position = self.appearance_button.mapToGlobal(
            self.appearance_button.rect().topRight()
        )

        selected_action = menu.exec(position)

        if selected_action:
            index = self.theme_selector.findData(
                selected_action.data()
            )

            if index >= 0:
                self.theme_selector.setCurrentIndex(index)

        menu.deleteLater()

    def toggle_sidebar(self):
        if self.width() < 950:
            return

        self.sidebar_collapsed = not self.sidebar_collapsed

        self.settings.setValue(
            "sidebar/collapsed",
            self.sidebar_collapsed
        )

        self.update_sidebar_layout()

    def update_sidebar_layout(self):
        narrow_window = self.width() < 950
        compact = self.sidebar_collapsed or narrow_window

        self.sidebar.setProperty("compact", compact)
        self.sidebar.setFixedWidth(64 if compact else 250)

        margin = 8 if compact else 16

        self.sidebar_layout.setContentsMargins(
            margin, 20, margin, 16
        )

        self.sidebar_layout.setSpacing(8)

        if compact and not self.brand_icon.isNull():
            self.brand_label.setPixmap(
                self.brand_icon.pixmap(
                    QSize(40, 40),
                    self.devicePixelRatioF()
                )
            )
        else:
            self.brand_label.setText(
                get_sidebar_wordmark(compact)
            )

        self.brand_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        self.brand_label.setToolTip("Noetic Margins")
        self.brand_label.setAccessibleName("Noetic Margins")
        self.brand_label.setMinimumHeight(38)

        self.workspace_section.setVisible(not compact)
        self.tools_section.setVisible(not compact)

        for button, label, icon_name in self.sidebar_buttons:
            button.setText("" if compact else label)

        self.appearance_label.setVisible(not compact)
        self.theme_selector.setVisible(not compact)
        self.appearance_button.setVisible(compact)

        if compact:
            toggle_icon = "panel-left-open"
            toggle_text = "Expand Sidebar"
        else:
            toggle_icon = "panel-left-close"
            toggle_text = "Collapse Sidebar"

        self.sidebar_toggle.setIcon(
            self.get_sidebar_icon(toggle_icon)
        )

        self.sidebar_toggle.setText(
            "" if compact else toggle_text
        )

        self.sidebar_toggle.setAccessibleName(toggle_text)
        self.sidebar_toggle.setEnabled(not narrow_window)

        if narrow_window:
            self.sidebar_toggle.setToolTip(
                "Expand the window to restore the sidebar"
            )
        else:
            self.sidebar_toggle.setToolTip(
                f"{toggle_text} (Ctrl+B)"
            )

        for widget in [
            self.sidebar,
            *self.sidebar.findChildren(QPushButton)
        ]:
            widget.style().unpolish(widget)
            widget.style().polish(widget)
            widget.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)

        if hasattr(self, "sidebar_collapsed"):
            was_narrow = event.oldSize().width() < 950
            is_narrow = event.size().width() < 950

            if was_narrow != is_narrow:
                self.update_sidebar_layout()


    def apply_theme(self):
        preference = self.theme_selector.currentData()
        theme = get_theme(preference)

        self.interface_scale = self.settings.value(
            "appearance/interface_scale",
            100,
            type=int
        )

        self.notebook_scale = self.settings.value(
            "appearance/notebook_scale",
            100,
            type=int
        )

        valid_scales = [100, 125, 150, 175, 200]

        if self.interface_scale not in valid_scales:
            self.interface_scale = 100

        if self.notebook_scale not in valid_scales:
            self.notebook_scale = 100

        interface_style = get_interface_typography(
            self.interface_scale
        )

        QApplication.instance().setStyleSheet(
            get_message_box_stylesheet(theme)
        )

        self.sidebar.setStyleSheet(
            get_sidebar_stylesheet(theme)
        )

        self.update_sidebar_layout()

        self.workspace.setStyleSheet(
            get_library_stylesheet(theme)
            + interface_style
        )

        self.recycle_page.apply_theme(
            theme,
            self.interface_scale
        )

        self.theme_selector.setStyleSheet(
            get_library_stylesheet(theme)
        )

        self.dashboard_page.setStyleSheet(
            get_dashboard_stylesheet(theme)
            + interface_style
        )

        self.update_library_dimensions()

        self.library_splitter.interface_scale = (
            self.interface_scale
        )

        self.library_splitter.update_orientation()

        self.dashboard_page.interface_scale = (
            self.interface_scale
        )

        self.dashboard_page.update_dashboard_layout()

        for grid in self.findChildren(AdaptiveControlGrid):
            grid.refresh_layout()

    def update_library_dimensions(self):
        scale = self.interface_scale

        row_height = scaled_size(44, scale)

        self.library_table.verticalHeader().setDefaultSectionSize(
            row_height
        )

        status_width = (
            self.library_table.fontMetrics()
            .horizontalAdvance("Completed")
            + scaled_size(64, scale)
        )

        self.library_table.setColumnWidth(
            3,
            status_width
        )

        self.library_table.setColumnWidth(
            4,
            scaled_size(200, scale)
        )

    def change_theme(self):
        preference = self.theme_selector.currentData()

        self.settings.setValue(
            "appearance/theme",
            preference
        )

        self.apply_theme()

    def system_theme_changed(self):
        if self.theme_selector.currentData() == "system":
            self.apply_theme()

    def open_shortcuts(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Keyboard Shortcuts")

        screen = self.screen().availableGeometry()

        dialog.resize(
            min(620, int(screen.width() * 0.9)),
            min(580, int(screen.height() * 0.9))
        )

        theme = get_theme(self.theme_selector.currentData())

        dialog.setStyleSheet(
            get_tool_dialog_stylesheet(theme)
            + get_interface_typography(self.interface_scale)
        )

        layout = QVBoxLayout(dialog)

        heading = QLabel("Keyboard Shortcuts")
        heading.setObjectName("toolHeading")
        layout.addWidget(heading)

        guide = QTextEdit()

        size = scaled_size(14, self.interface_scale)
        guide.setStyleSheet(f"font-size: {size}px;")

        guide.setReadOnly(True)
        guide.setTabChangesFocus(True)
        guide.setAccessibleName("Shortcut reference")

        layout.addWidget(guide)

        guide.append("<b>Main window</b>")

        for shortcut in self.main_shortcuts.values():
            keys = shortcut.key().toString()
            label = shortcut.whatsThis()
            guide.append(f"<b>{keys}</b> : {label}")

        guide.append(
            "Add Paper, Export and Toggle Sidebar are paused while typing. "
            "Narrow windows keep the sidebar compact."
        )

        guide.append("<br><b>My Library</b>")
        guide.append("Up / Down : Select a paper")
        guide.append("Enter : Open the selected paper")
        guide.append("Tab / Shift+Tab : Move between controls")

        guide.append("<br><b>Paper Details</b>")
        guide.append("F11 : Toggle focus mode")
        guide.append("Esc : Leave focus mode")

        guide.append("<br><b>PDF Text</b>")
        guide.append("Ctrl+F : Find in extracted text")
        guide.append("Enter / Shift+Enter : Next / previous match")
        guide.append("Esc in search : Clear the search")

        guide.moveCursor(guide.textCursor().MoveOperation.Start)

        close = QPushButton("Close")
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)

        guide.setFocus()
        dialog.exec()

    def open_about_dialog(self, parent):
        dialog = QDialog(parent)
        dialog.setWindowTitle("About Noetic Margins")
        dialog.setWindowIcon(self.brand_icon)

        screen = parent.screen().availableGeometry()

        dialog.resize(
            min(560, int(screen.width() * 0.9)),
            min(540, int(screen.height() * 0.9))
        )

        theme = get_theme(self.theme_selector.currentData())

        dialog.setStyleSheet(
            get_tool_dialog_stylesheet(theme)
            + get_interface_typography(self.interface_scale)
            + f'QWidget#aboutContent {{background: {theme["workspace"]};}}'
        )

        layout = QVBoxLayout(dialog)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setObjectName("aboutScroll")
        scroll.setAccessibleName("About Noetic Margins")
        scroll.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        layout.addWidget(scroll, 1)

        content = QWidget()
        content.setObjectName("aboutContent")

        body = QVBoxLayout(content)
        body.setSpacing(14)

        logo = QLabel()
        logo.setFixedSize(88, 88)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)

        logo.setStyleSheet(
            f"""
            background-color: {theme["sidebar"]};
            border-radius: 8px;
            """
        )

        logo.setPixmap(self.brand_icon.pixmap(72, 72))
        body.addWidget(logo)

        def add_text(text, heading=False):
            label = QLabel(text)
            label.setWordWrap(True)

            if heading:
                label.setObjectName("toolHeading")

            body.addWidget(label)

        add_text("Noetic Margins", True)
        add_text("Version 2.0 Preview 2 | MG Design")

        add_text("Created and developed by Matthew Graham")

        add_text("Contact: hello@mgdesignexcellence.com")

        add_text(
            "A personal research notebook for reading papers, "
            "recording questions and developing your own ideas."
        )

        add_text("Privacy and sharing", True)

        add_text(
            "Your library, notes and backups are stored locally. "
            "Attached PDFs stay at their original locations. "
            "Export for ChatGPT creates a Markdown file. "
            "Nothing is sent to ChatGPT automatically. "
            "Review the file before sharing it."
        )

        add_text("Development Transparency", True)

        add_text(
            "Noetic Margins is a personal research and Python "
            "learning project created and developed by Matthew Graham "
            "under the MG Design brand, with assistance from "
            "OpenAI Codex for programming guidance, code examples, "
            "implementation, debugging, testing, and documentation."
        )

        add_text(
            "Noetic Margins does not use built-in AI services. "
            "Your research remains local unless you choose "
            "to share it."
        )

        add_text("Acknowledgments", True)

        add_text(
            "Built with Python, PySide6 (Qt) and pypdf. "
            "Icons by Lucide. Fonts: Orbitron and Source Serif 4. "
            "Icon and font licenses are in assets/licenses."
        )

        body.addStretch()
        scroll.setWidget(content)

        close_button = QPushButton("Close")
        close_button.clicked.connect(dialog.accept)
        layout.addWidget(close_button)

        scroll.setFocus()
        dialog.exec()

    def open_settings_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Settings")

        screen_size = self.screen().availableGeometry()

        dialog.resize(
            min(600, int(screen_size.width() * 0.9)),
            min(600, int(screen_size.height() * 0.9))
        )

        theme = get_theme(self.theme_selector.currentData())

        dialog.setStyleSheet(
            get_tool_dialog_stylesheet(theme)
            + get_interface_typography(
                self.interface_scale
            )
        )

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)

        heading = QLabel("Settings")
        heading.setObjectName("toolHeading")
        layout.addWidget(heading)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content.setObjectName("settingsContent")

        content.setStyleSheet(
            f"""
            QWidget#settingsContent {{
                background-color: {theme["workspace"]};
            }}
            """
        )

        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(4, 4, 12, 4)
        content_layout.setSpacing(20)

        scroll_area.setWidget(content)
        layout.addWidget(scroll_area, 1)

        def add_section(title):
            label = QLabel(title)

            label.setStyleSheet(
                f"""
                font-size: 17px;
                font-weight: 600;
                color: {theme["text"]};
                border-bottom: 2px solid {theme["accent"]};
                padding-bottom: 6px;
                """
            )

            content_layout.addWidget(label)

            form = QFormLayout()
            form.setSpacing(14)

            form.setRowWrapPolicy(
                QFormLayout.RowWrapPolicy.WrapLongRows
            )

            form.setFieldGrowthPolicy(
                QFormLayout.FieldGrowthPolicy
                .AllNonFixedFieldsGrow
            )

            content_layout.addLayout(form)

            return form

        def add_dropdown(form, label, choices, current):
            dropdown = QComboBox()
            dropdown.setMinimumHeight(38)
            dropdown.setAccessibleName(label)

            for text, value in choices:
                dropdown.addItem(text, value)

            index = dropdown.findData(current)

            dropdown.setCurrentIndex(max(0, index))

            form.addRow(label, dropdown)

            return dropdown

        def add_text_size(form, label, setting_key):
            size_input = QSpinBox()

            size_input.setRange(12, 28)
            size_input.setSuffix(" px")
            size_input.setMinimumHeight(38)
            size_input.setAccessibleName(label)

            size_input.setValue(
                self.settings.value(
                    setting_key,
                    16,
                    type=int
                )
            )

            form.addRow(label, size_input)

            return size_input

        appearance_form = add_section("Appearance")

        theme_input = add_dropdown(
            appearance_form,
            "Theme",
            [(label, key) for label, key, _ in THEME_CHOICES],
            self.theme_selector.currentData()
        )

        sidebar_input = add_dropdown(
            appearance_form,
            "Sidebar",
            [
                ("Expanded", False),
                ("Compact", True)
            ],
            self.sidebar_collapsed
        )

        preview_input = add_dropdown(
            appearance_form,
            "Library Preview",
            [
                ("Visible", True),
                ("Hidden", False)
            ],
            self.preview_visible
        )

        typography_form = add_section(
            "Typography & Scaling"
        )

        scale_choices = [
            (f"{percentage}%", percentage)
            for percentage in range(100, 201, 25)
        ]

        interface_scale_input = add_dropdown(
            typography_form,
            "Interface Scale",
            scale_choices,
            self.interface_scale
        )

        notebook_scale_input = add_dropdown(
            typography_form,
            "Notebook Scale",
            scale_choices,
            self.notebook_scale
        )

        reading_form = add_section(
            "Reading & Research"
        )

        focus_input = add_dropdown(
            reading_form,
            "Preferred Focus",
            [
                ("Research Focus", "research"),
                ("Reading Focus", "reading"),
                ("Writing Focus", "writing")
            ],
            self.settings.value(
                "focus/preferred_mode",
                "research",
                type=str
            )
        )

        writing_size = add_text_size(
            reading_form,
            "Writing Text Size",
            "focus/writing_text_size"
        )

        research_size = add_text_size(
            reading_form,
            "Research Text Size",
            "focus/research_text_size"
        )

        backup_form = add_section("Backup & Retention")

        backup_preferences = self.get_backup_preferences()

        schedule_label = QLabel(
            "Every 30 minutes while the application is running, "
            "when the saved library has changed."
        )

        schedule_label.setWordWrap(True)

        backup_form.addRow(
            "Scheduled Backups",
            schedule_label
        )

        cleanup_input = add_dropdown(
            backup_form,
            "Automatic Cleanup",
            [
                ("Off", False),
                ("On", True)
            ],
            backup_preferences["cleanup_enabled"]
        )

        def add_retention_input(label, value):
            retention_input = QSpinBox()

            retention_input.setRange(1, 1000)
            retention_input.setValue(value)
            retention_input.setMinimumHeight(38)
            retention_input.setAccessibleName(label)

            retention_input.setSuffix(" backups")

            backup_form.addRow(
                label,
                retention_input
            )

            return retention_input

        automatic_input = add_retention_input(
            "Automatic Backups to Keep",
            backup_preferences["automatic_limit"]
        )

        scheduled_input = add_retention_input(
            "Scheduled Backups to Keep",
            backup_preferences["scheduled_limit"]
        )

        backup_notice = QLabel(
            "Automatic cleanup runs only after a successful "
            "scheduled backup. Manual, protected, legacy and "
            "unrecognized backups are excluded.\n\n"
            "Use Cleanup Preview in Backup & Restore to review "
            "eligible files before enabling automatic cleanup."
        )

        backup_notice.setWordWrap(True)

        backup_notice.setStyleSheet(
            f"""
            QLabel {{
                border-left: 4px solid {theme["accent"]};
                padding: 10px;
            }}
            """
        )

        backup_form.addRow(backup_notice)

        recycle_form = add_section("Recycle Bin")

        recycle_retention = add_dropdown(
            recycle_form,
            "Automatically Remove Papers",
            [
                ("Never", 0),
                ("After 30 days", 30),
                ("After 60 days", 60),
                ("After 90 days", 90),
                ("After 180 days", 180),
                ("After 365 days", 365)
            ],
            self.get_recycle_retention()
        )

        recycle_notice = QLabel(
            "Recycled papers are kept indefinitely by default. "
            "Automatic expiration permanently removes eligible "
            "records during scheduled maintenance.\n\n"
            "Original PDFs, recovery drafts and library backups "
            "are never removed by this setting."
        )

        recycle_notice.setWordWrap(True)

        recycle_notice.setStyleSheet(
            f"""
            QLabel {{
                border-left: 4px solid {theme["accent"]};
                padding: 10px;
            }}
            """
        )

        recycle_form.addRow(recycle_notice)

        shortcut_form = add_section("Keyboard Shortcuts")

        shortcut_form.setRowWrapPolicy(
            QFormLayout.RowWrapPolicy.WrapAllRows
        )

        editors = {}

        for action, default in self.shortcut_defaults.items():
            shortcut = self.main_shortcuts[action]
            label = shortcut.whatsThis()

            editor = QKeySequenceEdit(shortcut.key())
            editor.setMaximumSequenceLength(1)
            editor.setAccessibleName(label)

            editors[action] = editor

            reset = QPushButton("Reset")
            reset.setAutoDefault(False)
            reset.setAccessibleName(f"Reset {label}")

            reset.clicked.connect(
                lambda checked, e=editor, k=default:
                e.setKeySequence(QKeySequence(k))
            )

            row = QHBoxLayout()
            row.addWidget(editor, 1)
            row.addWidget(reset)

            shortcut_form.addRow(label, row)

        def reset_shortcuts():
            for action, editor in editors.items():
                editor.setKeySequence(
                    QKeySequence(self.shortcut_defaults[action])
                )

        reset_all = QPushButton("Reset All Shortcuts")
        reset_all.setAutoDefault(False)
        reset_all.clicked.connect(reset_shortcuts)

        shortcut_form.addRow(reset_all)

        about_button = QPushButton("About Noetic Margins")
        about_button.setAutoDefault(False)
        about_button.clicked.connect(
            lambda: self.open_about_dialog(dialog)
        )
        content_layout.addWidget(about_button)

        content_layout.addStretch()

        button_layout = QHBoxLayout()

        defaults_button = QPushButton("Restore Defaults")
        defaults_button.setMinimumHeight(38)
        defaults_button.setAutoDefault(False)

        button_layout.addWidget(defaults_button)
        button_layout.addStretch()

        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save |
            QDialogButtonBox.StandardButton.Cancel
        )

        button_layout.addWidget(button_box)

        layout.addLayout(button_layout)

        def restore_defaults():
            answer = QMessageBox.question(
                dialog,
                "Restore Defaults",
                "Reset these preferences to their defaults?\n\n"
                "Your papers, notes, PDFs, and backups will "
                "not be affected.\n\n"
                "Choose Save to apply the changes.",
                QMessageBox.StandardButton.Yes |
                QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )

            if answer != QMessageBox.StandardButton.Yes:
                return

            theme_input.setCurrentIndex(
                theme_input.findData("system")
            )

            sidebar_input.setCurrentIndex(
                sidebar_input.findData(False)
            )

            preview_input.setCurrentIndex(
                preview_input.findData(True)
            )

            focus_input.setCurrentIndex(
                focus_input.findData("research")
            )

            writing_size.setValue(16)
            research_size.setValue(16)

            interface_scale_input.setCurrentIndex(
                interface_scale_input.findData(100)
            )

            notebook_scale_input.setCurrentIndex(
                notebook_scale_input.findData(100)
            )

            cleanup_input.setCurrentIndex(
                cleanup_input.findData(False)
            )

            automatic_input.setValue(30)
            scheduled_input.setValue(20)

            recycle_retention.setCurrentIndex(
                recycle_retention.findData(0)
            )

            reset_shortcuts()

        def save_settings():
            draft = {
                action: editor.keySequence().toString()
                for action, editor in editors.items()
            }

            error = self.shortcut_error(draft)

            if error:
                action, message = error
                QMessageBox.warning(dialog, "Shortcut conflict", message)
                scroll_area.ensureWidgetVisible(editors[action])
                editors[action].setFocus()
                return

            previous_backup = self.get_backup_preferences()

            cleanup_enabled = cleanup_input.currentData()
            automatic_limit = automatic_input.value()
            scheduled_limit = scheduled_input.value()

            enabling_cleanup = (
                cleanup_enabled
                and not previous_backup["cleanup_enabled"]
            )

            reducing_limits = (
                cleanup_enabled
                and (
                    automatic_limit
                    < previous_backup["automatic_limit"]
                    or scheduled_limit
                    < previous_backup["scheduled_limit"]
                )
            )

            if enabling_cleanup or reducing_limits:
                confirmation = QMessageBox.warning(
                    dialog,
                    "Confirm Backup Retention",
                    "Automatic cleanup may permanently remove "
                    "older eligible backups after a successful "
                    "scheduled backup.\n\n"
                    f"Automatic backups retained: {automatic_limit}\n"
                    f"Scheduled backups retained: {scheduled_limit}\n\n"
                    "Manual, protected, legacy and unrecognized "
                    "backups will not be automatically removed.\n\n"
                    "Saving these settings will not immediately "
                    "delete any files.\n\n"
                    "Apply these settings?",
                    QMessageBox.StandardButton.Yes |
                    QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No
                )

                if confirmation != QMessageBox.StandardButton.Yes:
                    return

            retention_days = recycle_retention.currentData()

            previous_days = self.get_recycle_retention()

            if (
                retention_days != 0
                and (
                    previous_days == 0
                    or retention_days < previous_days
                )
            ):
                try:
                    candidates = (
                        recycle_bin.get_expiration_candidates(
                            retention_days
                        )
                    )

                except (
                    OSError, ValueError, RecursionError
                ) as error:
                    QMessageBox.warning(
                        dialog,
                        "Cannot Verify Recycle Bin",
                        str(error)
                    )
                    return

                answer = QMessageBox.warning(
                    dialog,
                    "Confirm Automatic Expiration",
                    "Recycled papers will be permanently "
                    f"removed after {retention_days} days.\n\n"
                    f"Currently eligible: {len(candidates)}\n\n"
                    "Original PDFs, recovery drafts, unreadable "
                    "records and library backups are excluded.\n\n"
                    "Records matching active paper IDs are "
                    "also excluded.\n\n"
                    "Saving this preference will not immediately "
                    "remove any records.\n\n"
                    "Enable this retention policy?",
                    QMessageBox.StandardButton.Yes |
                    QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No
                )

                if answer != QMessageBox.StandardButton.Yes:
                    return

            preferences = {
                "recycle_bin/retention_days": retention_days,
                "backups/cleanup_enabled": cleanup_enabled,
                "backups/automatic_limit": automatic_limit,
                "backups/scheduled_limit": scheduled_limit,
                "appearance/theme": theme_input.currentData(),
                "appearance/interface_scale": (
                    interface_scale_input.currentData()
                ),
                "appearance/notebook_scale": (
                    notebook_scale_input.currentData()
                ),
                "sidebar/collapsed": sidebar_input.currentData(),
                "library/preview_visible": preview_input.currentData(),
                "focus/preferred_mode": focus_input.currentData(),
                "focus/writing_text_size": writing_size.value(),
                "focus/research_text_size": research_size.value()
            }

            for action, keys in draft.items():
                preferences[f"shortcuts/{action}"] = keys

            for key, value in preferences.items():
                self.settings.setValue(key, value)

            self.settings.sync()

            if self.settings.status() != QSettings.Status.NoError:
                QMessageBox.critical(
                    dialog,
                    "Unable to Save Settings",
                    "Your preferences could not be saved."
                )
                return

            for action, keys in draft.items():
                self.main_shortcuts[action].setKey(QKeySequence(keys))

            with QSignalBlocker(self.theme_selector):
                self.theme_selector.setCurrentIndex(
                    self.theme_selector.findData(
                        preferences["appearance/theme"]
                    )
                )

            self.sidebar_collapsed = preferences[
                "sidebar/collapsed"
            ]

            self.preview_visible = preferences[
                "library/preview_visible"
            ]

            self.apply_theme()
            self.apply_preview_visibility()

            dialog.accept()

        defaults_button.clicked.connect(
            restore_defaults
        )

        button_box.accepted.connect(save_settings)
        button_box.rejected.connect(dialog.reject)

        theme_input.setFocus()

        dialog.exec()
        dialog.deleteLater()

    def refresh_recovery_notification(self):
        drafts, problems = draft_recovery.list_drafts()

        count = len(drafts)

        if count or problems:
            message = f"Recovery drafts available: {count}"

            if problems:
                message += f" | Unreadable: {len(problems)}"

            self.recovery_button.setText(
                f"{message}  -  Review Drafts"
            )
            self.statusBar().show()
        else:
            self.statusBar().hide()

    def open_recovery_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Draft Recovery")
        dialog.resize(800, 600)

        theme = get_theme(self.theme_selector.currentData())

        dialog.setStyleSheet(
            get_tool_dialog_stylesheet(theme)
        )

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        heading = QLabel("Draft Recovery")
        heading.setObjectName("toolHeading")
        layout.addWidget(heading)

        description = QLabel(
            "Review unfinished research before deciding "
            "what to recover or discard."
        )
        description.setWordWrap(True)
        layout.addWidget(description)

        selector = QComboBox()
        selector.setAccessibleName("Available recovery drafts")
        layout.addWidget(selector)

        timestamp = QLabel()
        layout.addWidget(timestamp)

        preview = QPlainTextEdit()
        preview.setReadOnly(True)
        preview.setAccessibleName("Recovery draft preview")
        layout.addWidget(preview, 1)

        message = QLabel()
        message.setAccessibleName("Recovery status")

        message.setStyleSheet(
            f"""
            QLabel {{
                border-left: 4px solid {theme["accent"]};
                padding: 10px;
                font-weight: 600;
            }}
            """
        )
        message.setWordWrap(True)
        layout.addWidget(message)

        tools = QHBoxLayout()

        copy_button = QPushButton("Copy Draft")
        export_button = QPushButton("Export Markdown")
        folder_button = QPushButton("Open Draft Folder")
        refresh_button = QPushButton("Refresh")

        copy_button.setAccessibleName(
            "Copy recovery draft to clipboard"
        )

        export_button.setAccessibleName(
            "Export recovery draft as Markdown"
        )

        folder_button.setAccessibleName(
            "Open recovery draft folder"
        )

        refresh_button.setAccessibleName(
            "Refresh available recovery drafts"
        )

        tools.addWidget(copy_button)
        tools.addWidget(export_button)
        tools.addStretch()
        tools.addWidget(folder_button)
        tools.addWidget(refresh_button)

        layout.addLayout(tools)

        buttons = QHBoxLayout()

        discard_button = QPushButton("Discard")
        later_button = QPushButton("Later")
        recover_button = QPushButton("Recover")

        buttons.addWidget(discard_button)
        buttons.addStretch()
        buttons.addWidget(later_button)
        buttons.addWidget(recover_button)

        layout.addLayout(buttons)

        editor_names = {
            "notes": "Personal Notes",
            "discovery": "Discovery",
            "journal": "Reading Journal",
            "review": "Final Review"
        }

        def selected_draft():
            item = selector.currentData()

            if isinstance(item, dict):
                return item

            return None

        def update_preview():
            item = selector.currentData()
            draft = selected_draft()

            preview.clear()
            timestamp.clear()
            message.clear()

            discard_button.setEnabled(draft is not None)
            copy_button.setEnabled(draft is not None)
            export_button.setEnabled(draft is not None)

            recover_button.setEnabled(False)
            recover_button.setText("Recover")

            if isinstance(item, str):
                message.setText(
                    "Unable to Read\n"
                    "This file could not be validated. "
                    "It has been preserved for manual inspection."
                )

                preview.setPlainText(item)
                return

            if draft is None:
                message.setText(
                    "No recovery drafts available."
                )
                return

            saved_at = datetime.fromisoformat(
                draft["updated_at"]
            ).astimezone()

            timestamp.setText(
                saved_at.strftime(
                    "Last snapshot: %B %d, %Y at %I:%M %p"
                )
            )

            sections = []

            for key, answer in draft["answers"].items():
                label = key.replace("_", " ").title()

                sections.append(
                    f"{label}\n{answer or '(Blank)'}"
                )

            preview.setPlainText("\n\n".join(sections))

            paper = next(
                (
                    item for item in self.papers
                    if item.get("paper_id") == draft["paper_id"]
                ),
                None
            )

            if paper is None:
                message.setText(
                    "Original Paper Missing\n"
                    "This draft has been preserved. "
                    "The original paper is unavailable."
                )

                recover_button.setText("Recover")
                return

            if draft_recovery.journal_already_saved(
                paper,
                draft
            ):
                message.setText(
                    "Already Saved\n"
                    "This journal entry is already in the "
                    "active library. The remaining recovery "
                    "draft can be safely discarded."
                )

                recover_button.setText("Already Saved")
                recover_button.setEnabled(False)
                return

            current = {
                key: paper.get(key) or ""
                for key in draft["original"]
            }

            conflict = (
                draft["editor"] != "journal"
                and current != draft["original"]
            )

            if conflict:
                message.setText(
                    "Conflict Detected\n"
                    "Your saved research has changed. "
                    "Compare both versions before deciding "
                    "what to keep."
                )

                recover_button.setText("Compare and Resolve")

            else:
                message.setText(
                    "Ready to Recover\n"
                    "Recovery opens an editable copy. "
                    "Your saved research will not change "
                    "until you explicitly save."
                )

                recover_button.setText("Recover")

            recover_button.setEnabled(True)

        def refresh_drafts():
            drafts, problems = draft_recovery.list_drafts()

            with QSignalBlocker(selector):
                selector.clear()

                for draft in sorted(
                    drafts,
                    key=lambda item: item["updated_at"],
                    reverse=True
                ):
                    editor = editor_names[draft["editor"]]

                    selector.addItem(
                        f'{draft["title"]} - {editor}',
                        draft
                    )

                for filename, error in problems:
                    selector.addItem(
                        f"Unable to Read - {filename}",
                        f"File: {filename}\n\n"
                        f"Validation error:\n{error}"
                    )

            if problems:
                description.setText(
                    f"{len(problems)} unreadable draft(s) "
                    "were preserved. Select one to view "
                    "its validation error."
                )
            else:
                description.setText(
                    "Review unfinished research before deciding "
                    "what to recover or discard."
                )

            update_preview()
            self.refresh_recovery_notification()

        def discard_draft():
            draft = selected_draft()

            if draft is None:
                return

            answer = QMessageBox.warning(
                dialog,
                "Discard Recovery Draft",
                "Permanently discard this unfinished draft?\n\n"
                "Your saved research will not be changed.",
                QMessageBox.StandardButton.Yes |
                QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )

            if answer != QMessageBox.StandardButton.Yes:
                return

            try:
                draft_recovery.delete_draft(draft)

            except (OSError, ValueError, RecursionError) as error:
                QMessageBox.critical(
                    dialog,
                    "Unable to Discard Draft",
                    str(error)
                )

            refresh_drafts()

        def recover_draft():
            draft = selected_draft()

            if draft is None:
                return

            self.open_recovered_editor(dialog, draft)
            refresh_drafts()

        def format_draft(draft):
            saved_at = datetime.fromisoformat(
                draft["updated_at"]
            ).astimezone()

            sections = [
                "# Recovered Research Draft",
                f'**Paper:** {draft["title"]}',
                f'**Editor:** {editor_names[draft["editor"]]}',
                saved_at.strftime(
                    "**Snapshot:** %B %d, %Y at %I:%M %p"
                )
            ]

            for key, answer in draft["answers"].items():
                label = key.replace("_", " ").title()

                sections.append(
                    f"## {label}\n\n{answer or '(Blank)'}"
                )

            return "\n\n".join(sections) + "\n"

        def copy_draft():
            draft = selected_draft()

            if draft is None:
                return

            QApplication.clipboard().setText(
                format_draft(draft)
            )

            QMessageBox.information(
                dialog,
                "Draft Copied",
                "The recovery draft has been copied "
                "to your clipboard."
            )

        def export_draft():
            draft = selected_draft()

            if draft is None:
                return

            try:
                settings = QSettings(
                    "MG Design", "Noetic Margins"
                )

                default_dir = os.path.join(
                    PROJECT_DIR, "exports"
                )

                export_dir = settings.value(
                    "export/last_folder",
                    default_dir,
                    type=str
                )

                if not os.path.isdir(export_dir):
                    export_dir = default_dir
                    os.makedirs(export_dir, exist_ok=True)

                timestamp = datetime.now().strftime(
                    "%Y%m%d-%H%M%S-%f"
                )

                filename = (
                    f'recovery-{draft["editor"]}-{timestamp}.md'
                )

                destination, _ = QFileDialog.getSaveFileName(
                    dialog,
                    "Export Recovery Draft",
                    os.path.join(export_dir, filename),
                    "Markdown Files (*.md)",
                    options=QFileDialog.Option.DontConfirmOverwrite
                )

                if not destination:
                    return

                path = Path(destination)

                if path.suffix.lower() != ".md":
                    path = Path(str(path) + ".md")

                if path.exists():
                    QMessageBox.warning(
                        dialog,
                        "File Already Exists",
                        "Choose a different filename to avoid "
                        "overwriting an existing file."
                    )
                    return

                data = format_draft(draft).encode("utf-8")

                write_verified(path, data)

                settings.setValue(
                    "export/last_folder",
                    str(path.parent)
                )

            except (OSError, ValueError) as error:
                QMessageBox.critical(
                    dialog,
                    "Export Failed",
                    f"The draft could not be exported.\n\n{error}"
                )
                return

            QMessageBox.information(
                dialog,
                "Draft Exported",
                f"Your research was exported to:\n\n{path}"
            )

        def open_draft_folder():
            try:
                folder = draft_recovery.draft_folder()
                folder.mkdir(parents=True, exist_ok=True)

                os.startfile(str(folder))

            except OSError as error:
                QMessageBox.critical(
                    dialog,
                    "Unable to Open Draft Folder",
                    str(error)
                )

        copy_button.clicked.connect(copy_draft)
        export_button.clicked.connect(export_draft)
        folder_button.clicked.connect(open_draft_folder)
        refresh_button.clicked.connect(refresh_drafts)

        selector.currentIndexChanged.connect(update_preview)
        discard_button.clicked.connect(discard_draft)
        recover_button.clicked.connect(recover_draft)
        later_button.clicked.connect(dialog.reject)

        refresh_drafts()

        dialog.exec()
        dialog.deleteLater()

    def open_recovered_editor(self, parent, draft):
        try:
            path = draft_recovery.validate_draft(draft)
            draft_recovery.check_current(path, draft)

            papers = load_papers()

        except (OSError, ValueError, RecursionError) as error:
            QMessageBox.warning(
                parent,
                "Unable to Recover Draft",
                str(error)
            )
            return

        paper = next(
            (
                item for item in papers
                if item.get("paper_id") == draft["paper_id"]
            ),
            None
        )

        if paper is None:
            QMessageBox.warning(
                parent,
                "Paper Not Found",
                "The original paper is unavailable."
            )
            return

        current = {
            key: paper.get(key) or ""
            for key in draft["original"]
        }

        conflict = (
            draft["editor"] != "journal"
            and current != draft["original"]
        )

        dialog = ProtectedDialog(parent)
        dialog.setWindowTitle("Recovered Research")
        dialog.resize(800, 650)

        theme = get_theme(self.theme_selector.currentData())

        dialog.setStyleSheet(
            get_research_stylesheet(theme)
            + get_notebook_typography(self.notebook_scale)
        )

        layout = QVBoxLayout(dialog)

        heading = QLabel(draft["title"])
        heading.setTextFormat(Qt.TextFormat.PlainText)
        heading.setWordWrap(True)
        layout.addWidget(heading)

        if conflict:
            dialog.setWindowTitle("Resolve Research Conflict")
            dialog.resize(1050, 750)

            notice_text = (
                "Conflict Detected: Compare both versions below. "
                "Your editable resolution starts with the saved "
                "research. Copy or combine any draft content "
                "you want to keep."
            )
        else:
            notice_text = (
                "Recovered draft. Review your work before saving. "
                "Closing without saving preserves the original draft."
            )

        notice = QLabel(notice_text)
        notice.setWordWrap(True)
        layout.addWidget(notice)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)

        content = QWidget()
        form = QVBoxLayout(content)
        form.setSpacing(16)

        inputs = {}

        initial_answers = (
            current.copy()
            if conflict
            else draft["answers"].copy()
        )

        for key, answer in draft["answers"].items():
            label = key.replace("_", " ").title()

            heading = QLabel(label)
            heading.setObjectName("researchQuestion")
            form.addWidget(heading)

            if conflict:
                comparison = QSplitter(
                    Qt.Orientation.Horizontal
                )

                comparison.setChildrenCollapsible(False)

                for title, text in (
                    ("Saved Research", current[key]),
                    ("Recovered Draft", answer)
                ):
                    panel = QWidget()
                    panel_layout = QVBoxLayout(panel)
                    panel_layout.setContentsMargins(0, 0, 0, 0)

                    panel_layout.addWidget(QLabel(title))

                    viewer = QPlainTextEdit()
                    viewer.setReadOnly(True)
                    viewer.setTabChangesFocus(True)
                    viewer.setAccessibleName(
                        f"{label}: {title}"
                    )
                    viewer.setMinimumHeight(130)
                    viewer.setPlainText(text)
                    viewer.setPlaceholderText("(Blank)")

                    panel_layout.addWidget(viewer)
                    comparison.addWidget(panel)

                comparison.setStretchFactor(0, 1)
                comparison.setStretchFactor(1, 1)

                form.addWidget(comparison)
                form.addWidget(QLabel("Your Resolution"))

            field = QPlainTextEdit()
            field.setAccessibleName(
                f"{label}: Your Resolution"
                if conflict else label
            )
            field.setTabChangesFocus(True)
            field.setMinimumHeight(120)
            field.setPlainText(initial_answers[key])

            inputs[key] = field
            form.addWidget(field)

        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save |
            QDialogButtonBox.StandardButton.Cancel
        )

        save_button = buttons.button(
            QDialogButtonBox.StandardButton.Save
        )

        save_button.setText(
            "Save Resolution"
            if conflict
            else "Save Recovered Research"
        )

        layout.addWidget(buttons)

        def current_answers():
            return {
                key: field.toPlainText()
                for key, field in inputs.items()
            }

        def has_unsaved_changes():
            return current_answers() != initial_answers

        dialog.has_unsaved_changes = has_unsaved_changes

        def save_recovered():
            answers = current_answers()

            if conflict:
                if answers == current:
                    QMessageBox.information(
                        dialog,
                        "No Changes Made",
                        "Your resolution matches the saved research. "
                        "Use Discard in Draft Recovery if you want "
                        "to remove the draft without changing "
                        "your research."
                    )
                    return

                confirmation = QMessageBox.warning(
                    dialog,
                    "Save Resolved Research",
                    "Save your resolved version of this research?\n\n"
                    "Your current library will be backed up "
                    "before saving. The recovery draft will be "
                    "removed after a successful save.",
                    QMessageBox.StandardButton.Yes |
                    QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No
                )

                if confirmation != QMessageBox.StandardButton.Yes:
                    return

            try:
                draft_recovery.check_current(path, draft)

                latest = load_papers()

                if latest != papers:
                    raise ValueError(
                        "The library changed during recovery. "
                        "Reopen the draft before saving."
                    )

                target = next(
                    item for item in latest
                    if item.get("paper_id") == draft["paper_id"]
                )

                if draft["editor"] == "journal":
                    entry = {
                        key: value.strip()
                        for key, value in answers.items()
                        if value.strip()
                    }

                    if not entry:
                        QMessageBox.warning(
                            dialog,
                            "Empty Journal Entry",
                            "Please answer at least one question."
                        )
                        return

                    if draft_recovery.journal_already_saved(
                        target,
                        draft
                    ):
                        QMessageBox.information(
                            dialog,
                            "Journal Entry Already Saved",
                            "This recovery draft has already "
                            "been saved to the reading journal.\n\n"
                            "No duplicate entry was created. "
                            "You can discard the remaining draft "
                            "from Draft Recovery."
                        )
                        return

                    entry["recovery_id"] = (
                        draft_recovery.journal_recovery_id(
                            draft
                        )
                    )

                    entry["timestamp"] = datetime.now().isoformat(
                        timespec="seconds"
                    )

                    target.setdefault(
                        "reading_journal", []
                    ).append(entry)

                else:
                    target.update(answers)

                save_papers(
                    latest,
                    backup_type="protected"
                )

            except (OSError, ValueError, RecursionError) as error:
                QMessageBox.critical(
                    dialog,
                    "Recovery Save Failed",
                    str(error)
                )
                return

            try:
                draft_recovery.delete_draft(draft)

            except (OSError, ValueError, RecursionError) as error:
                QMessageBox.warning(
                    dialog,
                    "Research Saved",
                    "Your research was saved, but the recovery "
                    f"draft could not be removed.\n\n{error}"
                )

            self.refresh_library()
            dialog.accept()

        buttons.accepted.connect(save_recovered)
        buttons.rejected.connect(dialog.reject)

        next(iter(inputs.values())).setFocus()

        dialog.exec()
        dialog.deleteLater()

    def open_backup_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Backup & Restore")
        dialog.resize(1050, 650)

        theme = get_theme(self.theme_selector.currentData())

        dialog.setStyleSheet(
            get_tool_dialog_stylesheet(theme)
        )

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        heading = QLabel("Backup & Restore")
        heading.setObjectName("toolHeading")

        layout.addWidget(heading)

        library_count = QLabel(
            f"Current Library: {len(self.papers)} papers"
        )

        backup_count = QLabel()

        layout.addWidget(library_count)
        layout.addWidget(backup_count)

        filter_layout = QHBoxLayout()

        filter_label = QLabel("Category")

        category_filter = QComboBox()
        category_filter.setAccessibleName(
            "Filter backups by category"
        )

        category_filter.addItem("All Categories", "all")
        category_filter.addItem("Manual", "manual")
        category_filter.addItem("Automatic", "automatic")
        category_filter.addItem("Scheduled", "scheduled")
        category_filter.addItem("Protected", "protected")
        category_filter.addItem("Legacy", "legacy")
        category_filter.addItem("Unknown", "unknown")

        filter_layout.addWidget(filter_label)
        filter_layout.addWidget(category_filter)
        filter_layout.addStretch()

        layout.addLayout(filter_layout)

        backup_table = QTableWidget()
        backup_table.setColumnCount(5)

        backup_table.setHorizontalHeaderLabels([
            "Backup Date",
            "Filename",
            "Category",
            "Size",
            "Protection"
        ])

        backup_table.setAccessibleName("Library backups")
        backup_table.verticalHeader().setVisible(False)

        backup_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        backup_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        backup_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        header = backup_table.horizontalHeader()

        header.setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )

        for column in (0, 2, 3, 4):
            header.setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents
            )

        layout.addWidget(backup_table, 1)

        backup_dir = os.path.join(PROJECT_DIR, "backups")

        displayed_files = {}

        def format_size(size):
            if size < 1024:
                return f"{size} B"

            if size < 1024 ** 2:
                return f"{size / 1024:.1f} KB"

            if size < 1024 ** 3:
                return f"{size / 1024 ** 2:.1f} MB"

            return f"{size / 1024 ** 3:.2f} GB"

        def refresh_backups():
            backup_table.setRowCount(0)
            displayed_files.clear()

            try:
                backups = get_available_backups()

            except OSError as error:
                backup_count.setText(
                    "Backup information unavailable."
                )

                QMessageBox.critical(
                    dialog,
                    "Unable to Load Backups",
                    str(error)
                )
                return

            selected_category = category_filter.currentData()

            total_size = 0
            protected_count = 0
            unavailable_count = 0
            visible_backups = []

            for filename in backups:
                path = Path(backup_dir) / filename
                metadata = get_backup_metadata(filename)

                if metadata["protected"]:
                    protected_count += 1

                try:
                    file_info = path.stat()
                    displayed_files[filename] = file_info

                    size = file_info.st_size
                    total_size += size
                    size_text = format_size(size)

                except OSError:
                    size_text = "Unavailable"
                    unavailable_count += 1

                if (
                    selected_category != "all"
                    and metadata["type"] != selected_category
                ):
                    continue

                visible_backups.append(
                    (filename, metadata, size_text)
                )

            backup_table.setRowCount(len(visible_backups))

            for row, record in enumerate(visible_backups):
                filename, metadata, size_text = record

                if metadata["created"] is not None:
                    date_text = metadata["created"].strftime(
                        "%m/%d/%Y %I:%M %p"
                    )
                else:
                    date_text = "Unknown"

                category = metadata["type"].title()

                protection = (
                    "Protected"
                    if metadata["protected"]
                    else "Retention Policy"
                )

                values = [
                    date_text,
                    filename,
                    category,
                    size_text,
                    protection
                ]

                for column, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    item.setToolTip(value)

                    backup_table.setItem(
                        row, column, item
                    )

            summary = (
                f"Showing {len(visible_backups)} "
                f"of {len(backups)} backups"
                f"    |    Storage: {format_size(total_size)}"
                f"    |    Protected: {protected_count}"
            )

            if unavailable_count:
                summary += (
                    f"    |    Unavailable: {unavailable_count}"
                )

            backup_count.setText(summary)
            backup_count.setWordWrap(True)

            update_backup_buttons()

        def create_backup():
            library_path = os.path.join(
                PROJECT_DIR,
                "papers.json"
            )

            if not os.path.isfile(library_path):
                QMessageBox.information(
                    dialog,
                    "Create Backup",
                    "There is no saved library to back up."
                )
                return

            try:
                backup_library()

            except (OSError, ValueError) as error:
                QMessageBox.critical(
                    dialog,
                    "Backup Failed",
                    str(error)
                )
                return

            refresh_backups()

            QMessageBox.information(
                dialog,
                "Backup Successful",
                "Your library backup has been created."
            )

        def open_backup_folder():
            try:
                os.makedirs(backup_dir, exist_ok=True)
                os.startfile(backup_dir)

            except OSError as error:
                QMessageBox.critical(
                    dialog,
                    "Unable to Open Backup Folder",
                    str(error)
                )

        def load_selected_backup():
            row = backup_table.currentRow()

            if row < 0:
                QMessageBox.information(
                    dialog,
                    "Select a Backup",
                    "Please select a backup first."
                )
                return None

            filename = backup_table.item(row, 1).text()
            backup_path = os.path.join(backup_dir, filename)

            try:
                backup_papers = load_backup(backup_path)

            except (OSError, ValueError) as error:
                QMessageBox.warning(
                    dialog,
                    "Cannot Use Backup",
                    str(error)
                )
                return None

            return filename, backup_papers

        def preview_backup():
            result = load_selected_backup()

            if result is None:
                return

            filename, backup_papers = result

            stats = get_library_stats(backup_papers)

            titles = [
                paper["title"]
                for paper in backup_papers[:5]
            ]

            title_preview = "\n".join(
                f"- {title}" for title in titles
            )

            if not title_preview:
                title_preview = "This backup contains no papers."

            if len(backup_papers) > 5:
                remaining = len(backup_papers) - 5
                title_preview += f"\n...and {remaining} more."

            message = QMessageBox(dialog)
            message.setWindowTitle("Backup Preview")
            message.setIcon(QMessageBox.Icon.Information)
            message.setTextFormat(Qt.TextFormat.PlainText)

            message.setText(
                f"Filename: {filename}\n\n"
                "Backup validation: Passed\n\n"
                f"Total Papers: {stats['total']}\n"
                f"To Read: {stats['to read']}\n"
                f"Reading: {stats['reading']}\n"
                f"Completed: {stats['read']}\n\n"
                f"Current Library: {len(self.papers)} papers\n\n"
                f"Preview Titles:\n{title_preview}"
            )

            message.exec()

        def restore_selected_backup():
            result = load_selected_backup()

            if result is None:
                return

            filename, backup_papers = result

            warning = (
                f"Selected backup: {filename}\n\n"
                f"Current library: {len(self.papers)} papers\n"
                f"Selected backup: {len(backup_papers)} papers\n\n"
                "This will replace your entire current library.\n\n"
                "Your existing saved library will be automatically "
                "backed up before restoration.\n\n"
            )

            if not backup_papers:
                warning += (
                    "WARNING: This backup contains no papers. "
                    "Restoring it will empty your library.\n\n"
                )

            warning += "Do you want to continue?"

            confirmation = QMessageBox(dialog)
            confirmation.setWindowTitle("Restore Backup")
            confirmation.setIcon(QMessageBox.Icon.Warning)
            confirmation.setTextFormat(Qt.TextFormat.PlainText)
            confirmation.setText(warning)

            confirmation.setStandardButtons(
                QMessageBox.StandardButton.Yes |
                QMessageBox.StandardButton.No
            )

            confirmation.setDefaultButton(
                QMessageBox.StandardButton.No
            )

            answer = confirmation.exec()

            if answer != QMessageBox.StandardButton.Yes:
                return

            try:
                current_papers = load_papers()

                if current_papers != self.papers:
                    QMessageBox.warning(
                        dialog,
                        "Library Changed",
                        "Your library has changed since it was "
                        "loaded.\n\nPlease reopen the application "
                        "before restoring a backup."
                    )
                    return
                
                assign_missing_ids(backup_papers)
                save_papers(
                    backup_papers,
                    backup_type="protected"
                )

            except (OSError, ValueError, TypeError) as error:
                QMessageBox.critical(
                    dialog,
                    "Restore Failed",
                    f"Unable to restore the backup.\n\n{error}"
                )
                return

            self.library_table.selectionModel().clear()
            self.papers = backup_papers
            self.display_library()
            self.refresh_dashboard()

            library_count.setText(
                f"Current Library: {len(self.papers)} papers"
            )

            refresh_backups()

            QMessageBox.information(
                dialog,
                "Restore Successful",
                f"Successfully restored {len(backup_papers)} papers."
            )

        def selected_backup():
            row = backup_table.currentRow()

            if row < 0 or not backup_table.selectedItems():
                return None

            item = backup_table.item(row, 1)

            if item is None:
                return None

            return item.text()

        def update_backup_buttons():
            filename = selected_backup()
            selected = filename is not None

            preview_button.setEnabled(selected)
            restore_button.setEnabled(selected)
            delete_button.setEnabled(selected)

            can_protect = False

            if selected:
                metadata = get_backup_metadata(filename)
                can_protect = not metadata["protected"]

            protect_button.setEnabled(can_protect)

        def checked_backup_path(filename):
            folder = Path(backup_dir)
            path = folder / filename

            if (
                folder.is_symlink()
                or folder.is_junction()
                or path.is_symlink()
                or not path.is_file()
                or path.parent != folder
            ):
                raise ValueError(
                    "This backup cannot be safely modified."
                )

            if path.stat() != displayed_files.get(filename):
                raise ValueError(
                    "The backup changed. Refresh the list "
                    "before continuing."
                )

            return path

        def protect_backup():
            filename = selected_backup()

            if filename is None:
                return

            metadata = get_backup_metadata(filename)

            if metadata["protected"]:
                return

            answer = QMessageBox.question(
                dialog,
                "Protect Backup",
                "Protect this backup from automatic cleanup?\n\n"
                f"{filename}\n\n"
                "Its category will change to Protected.",
                QMessageBox.StandardButton.Yes |
                QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )

            if answer != QMessageBox.StandardButton.Yes:
                return

            try:
                source = checked_backup_path(filename)

                stamp = metadata["created"].strftime(
                    "%Y%m%d-%H%M%S-%f"
                )

                destination = source.with_name(
                    f"papers-{stamp}-protected.json"
                )

                if destination.exists():
                    raise FileExistsError(
                        "A protected backup with this timestamp "
                        "already exists."
                    )

                if os.name != "nt":
                    raise OSError(
                        "Backup protection currently requires Windows."
                    )

                source.rename(destination)

            except (OSError, ValueError) as error:
                QMessageBox.warning(
                    dialog,
                    "Protection Failed",
                    str(error)
                )
                return

            refresh_backups()

            QMessageBox.information(
                dialog,
                "Backup Protected",
                "This backup is now excluded from "
                "automatic cleanup."
            )

        def delete_backup():
            filename = selected_backup()

            if filename is None:
                return

            metadata = get_backup_metadata(filename)

            if metadata["type"] == "unknown":
                QMessageBox.warning(
                    dialog,
                    "Unrecognized Backup",
                    "Unrecognized files cannot be deleted "
                    "through backup management."
                )
                return

            warning = (
                "Permanently delete this backup?\n\n"
                f"{filename}\n\n"
                "This cannot be undone. Your current library "
                "will not be changed."
            )

            if metadata["protected"]:
                warning += (
                    "\n\nWARNING: This backup is protected "
                    "from automatic cleanup."
                )

            answer = QMessageBox.warning(
                dialog,
                "Delete Backup",
                warning,
                QMessageBox.StandardButton.Yes |
                QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )

            if answer != QMessageBox.StandardButton.Yes:
                return

            try:
                path = checked_backup_path(filename)

                load_backup(path)

                path.unlink()

            except (
                OSError, ValueError, RecursionError
            ) as error:
                QMessageBox.warning(
                    dialog,
                    "Unable to Delete Backup",
                    str(error)
                )
                return

            refresh_backups()

        def preview_cleanup():
            try:
                preferences = self.get_backup_preferences()

                automatic_limit = preferences["automatic_limit"]
                scheduled_limit = preferences["scheduled_limit"]

                candidates = get_retention_candidates(
                    automatic_limit,
                    scheduled_limit
                )

                total_size = 0
                lines = []

                for candidate in candidates:
                    filename = candidate["filename"]
                    path = Path(backup_dir) / filename

                    size = path.stat().st_size
                    total_size += size

                    lines.append(
                        f"{filename}  |  {format_size(size)}"
                    )

            except (
                OSError, ValueError, TypeError, RecursionError
            ) as error:
                QMessageBox.warning(
                    dialog,
                    "Cleanup Preview Failed",
                    str(error)
                )
                return

            preview = QDialog(dialog)
            preview.setWindowTitle("Backup Cleanup Preview")
            preview.resize(750, 500)

            preview_layout = QVBoxLayout(preview)
            preview_layout.setContentsMargins(24, 24, 24, 24)
            preview_layout.setSpacing(14)

            summary = QLabel(
                f"Automatic retention: {automatic_limit}\n"
                f"Scheduled retention: {scheduled_limit}\n\n"
                f"Eligible backups: {len(candidates)}\n"
                f"Potential storage savings: "
                f"{format_size(total_size)}"
            )

            preview_layout.addWidget(summary)

            file_list = QPlainTextEdit()
            file_list.setReadOnly(True)
            file_list.setAccessibleName(
                "Backups eligible for cleanup"
            )

            file_list.setPlainText(
                "\n".join(lines)
                if lines
                else "No backups currently exceed retention limits."
            )

            preview_layout.addWidget(file_list, 1)

            notice = QLabel(
                "Preview only. No files have been deleted. "
                "Eligibility may change before the next "
                "scheduled backup."
            )
            notice.setWordWrap(True)

            preview_layout.addWidget(notice)

            close = QPushButton("Close")
            close.clicked.connect(preview.accept)
            preview_layout.addWidget(close)

            preview.exec()
            preview.deleteLater()

        preview_button = QPushButton("Preview Backup")
        restore_button = QPushButton("Restore Backup")
        restore_button.setObjectName("restoreButton")

        create_button = QPushButton("Create Backup")
        folder_button = QPushButton("Open Folder")
        refresh_button = QPushButton("Refresh")

        protect_button = QPushButton("Protect")
        delete_button = QPushButton("Delete Backup")
        cleanup_button = QPushButton("Cleanup Preview")

        preview_button.clicked.connect(preview_backup)
        restore_button.clicked.connect(restore_selected_backup)
        create_button.clicked.connect(create_backup)
        folder_button.clicked.connect(open_backup_folder)
        refresh_button.clicked.connect(refresh_backups)

        protect_button.clicked.connect(protect_backup)
        delete_button.clicked.connect(delete_backup)
        cleanup_button.clicked.connect(preview_cleanup)

        backup_table.itemSelectionChanged.connect(
            update_backup_buttons
        )

        category_filter.currentIndexChanged.connect(
            refresh_backups
        )

        controls = QHBoxLayout()

        controls.addWidget(create_button)
        controls.addWidget(folder_button)
        controls.addWidget(refresh_button)
        controls.addStretch()
        controls.addWidget(preview_button)
        controls.addWidget(restore_button)

        layout.addLayout(controls)

        management = QHBoxLayout()

        management.addWidget(cleanup_button)
        management.addStretch()
        management.addWidget(protect_button)
        management.addWidget(delete_button)

        layout.addLayout(management)

        update_backup_buttons()

        backup_notice = QLabel(
            "Library backups include notes, research responses, "
            "and PDF paths, but not the original PDF files."
        )

        backup_notice.setWordWrap(True)
        layout.addWidget(backup_notice)

        close_button = QPushButton("Close")
        close_button.clicked.connect(dialog.reject)

        footer = QHBoxLayout()
        footer.addStretch()
        footer.addWidget(close_button)

        layout.addLayout(footer)

        refresh_backups()

        dialog.exec()
        dialog.deleteLater()

    def open_export_dialog(self):
        if not self.papers:
            QMessageBox.information(
                self,
                "Export for ChatGPT",
                "Your library is empty."
            )
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Export for ChatGPT")
        dialog.resize(700, 550)

        theme = get_theme(self.theme_selector.currentData())

        dialog.setStyleSheet(
            get_tool_dialog_stylesheet(theme)
        )

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        heading = QLabel("Export for ChatGPT")
        heading.setObjectName("toolHeading")

        layout.addWidget(heading)

        paper_list = QListWidget()
        export_search = QLineEdit()
        export_search.setPlaceholderText(
            "Search by title, author, or year..."
        )
        export_search.setClearButtonEnabled(True)
        export_search.setMinimumHeight(38)

        layout.addWidget(export_search)

        for paper_index in self.paper_order:
            paper = self.papers[paper_index]

            title = paper.get("title") or "Untitled"
            author = paper.get("author") or "Unknown Author"
            year = paper.get("publication_year") or "Unknown"

            item = QListWidgetItem(
                f"{title} - {author} ({year})"
            )

            item.setFlags(
                item.flags() | Qt.ItemFlag.ItemIsUserCheckable
            )

            item.setCheckState(Qt.CheckState.Unchecked)

            item.setData(
                Qt.ItemDataRole.UserRole,
                paper_index
            )

            paper_list.addItem(item)

        layout.addWidget(paper_list, 1)
        selection_layout = QHBoxLayout()

        select_all_button = QPushButton("Select All")
        clear_selection_button = QPushButton("Clear Selection")

        selection_layout.addWidget(select_all_button)
        selection_layout.addWidget(clear_selection_button)
        selection_layout.addStretch()

        layout.addLayout(selection_layout)

        selection_count = QLabel("0 papers selected")
        layout.addWidget(selection_count)

        button_layout = QHBoxLayout()
        button_layout.addStretch()

        cancel_button = QPushButton("Cancel")
        export_button = QPushButton("Export")

        export_button.setEnabled(False)

        def get_selected_papers():
            selected = []

            for index in range(paper_list.count()):
                item = paper_list.item(index)

                if item.checkState() == Qt.CheckState.Checked:
                    paper_index = item.data(Qt.ItemDataRole.UserRole)
                    selected.append(self.papers[paper_index])

            return selected

        def update_selection_count():
            count = len(get_selected_papers())
            label = "paper" if count == 1 else "papers"

            selection_count.setText(
                f"{count} {label} selected"
            )

            export_button.setEnabled(count > 0)

        def filter_export_list():
            search_text = export_search.text().strip().casefold()

            for index in range(paper_list.count()):
                item = paper_list.item(index)
                item.setHidden(
                    search_text not in item.text().casefold()
                )

        def select_all():
            with QSignalBlocker(paper_list):
                for index in range(paper_list.count()):
                    item = paper_list.item(index)

                    if not item.isHidden():
                        item.setCheckState(Qt.CheckState.Checked)

            update_selection_count()

        def clear_selection():
            with QSignalBlocker(paper_list):
                for index in range(paper_list.count()):
                    paper_list.item(index).setCheckState(
                        Qt.CheckState.Unchecked
                    )

            update_selection_count()

        def export_selected():
            selected = get_selected_papers()

            if not selected:
                return

            try:
                settings = QSettings("MG Design", "Noetic Margins")

                default_dir = os.path.join(PROJECT_DIR, "exports")

                export_dir = settings.value(
                    "export/last_folder",
                    default_dir,
                    type=str
                )

                if not os.path.isdir(export_dir):
                    export_dir = default_dir
                    os.makedirs(export_dir, exist_ok=True)

                timestamp = datetime.now().strftime(
                    "%Y%m%d-%H%M%S-%f"
                )

                filename = f"research-{timestamp}.md"

                save_dialog = QFileDialog(dialog)
                save_dialog.setWindowTitle("Save Research Export")

                save_dialog.setAcceptMode(
                    QFileDialog.AcceptMode.AcceptSave
                )

                save_dialog.setNameFilter(
                    "Markdown Files (*.md)"
                )

                save_dialog.setDefaultSuffix("md")
                save_dialog.setDirectory(export_dir)
                save_dialog.selectFile(filename)

                if save_dialog.exec() != QDialog.DialogCode.Accepted:
                    return

                export_path = save_dialog.selectedFiles()[0]

                export_path = save_chatgpt_export(
                    selected,
                    export_path
                )

            except (OSError, KeyError, TypeError, ValueError) as error:
                QMessageBox.critical(
                    dialog,
                    "Export Failed",
                    f"Unable to export papers.\n\n{error}"
                )
                return

            settings.setValue(
                "export/last_folder",
                os.path.dirname(export_path)
            )

            QMessageBox.information(
                dialog,
                "Export Successful",
                f"Exported {len(selected)} paper(s).\n\n"
                f"Saved to:\n{export_path}"
            )

            dialog.accept()

        paper_list.itemChanged.connect(update_selection_count)
        export_search.textChanged.connect(filter_export_list)

        select_all_button.clicked.connect(select_all)
        clear_selection_button.clicked.connect(clear_selection)

        export_button.clicked.connect(export_selected)
        cancel_button.clicked.connect(dialog.reject)

        button_layout.addWidget(cancel_button)
        button_layout.addWidget(export_button)

        layout.addLayout(button_layout)

        dialog.exec()
        dialog.deleteLater()

    def show_dashboard(self):
        self.workspace_stack.setCurrentWidget(self.dashboard_page)
        self.dashboard_button.setChecked(True)

    def show_library(self):
        self.workspace_stack.setCurrentWidget(self.workspace)
        self.library_button.setChecked(True)

    def show_recycle_bin(self):
        self.recycle_page.set_library(self.papers)

        self.workspace_stack.setCurrentWidget(
            self.recycle_page
        )

        self.recycle_button.setChecked(True)

    def open_dashboard_paper(
        self,
        paper,
        open_pdf=False,
        open_journal=False
    ):
        paper_index = next(
            index
            for index, item in enumerate(self.papers)
            if item is paper
        )

        display_row = self.paper_order.index(paper_index)

        self.open_paper_details(
            display_row,
            0,
            open_pdf=open_pdf,
            open_journal=open_journal
        )

    def add_dashboard_journal_entry(self, paper):
        paper_index = next(
            index
            for index, item in enumerate(self.papers)
            if item is paper
        )

        result = self.open_journal_entry_dialog(
            self,
            paper_index
        )

        if result == QDialog.DialogCode.Accepted:
            self.display_library()
            self.refresh_dashboard()

    def create_dashboard_actions(
        self,
        paper,
        include_journal=False
    ):
        open_button = QPushButton("Open Paper")
        pdf_button = QPushButton("Read PDF")

        buttons = [open_button, pdf_button]

        open_button.clicked.connect(
            lambda: self.open_dashboard_paper(paper)
        )

        pdf_button.clicked.connect(
            lambda: self.open_dashboard_paper(
                paper,
                open_pdf=True
            )
        )

        pdf_path = paper.get("pdf_path") or ""

        pdf_available = (
            pdf_path.lower().endswith(".pdf")
            and pdf_file_exists(pdf_path)
        )

        pdf_button.setEnabled(pdf_available)

        if not pdf_available:
            pdf_button.setToolTip("No PDF file available")

        if include_journal:
            journal_button = QPushButton(
                "Add Journal Entry"
            )

            journal_button.clicked.connect(
                lambda: self.add_dashboard_journal_entry(
                    paper
                )
            )

            buttons.append(journal_button)

        for button in buttons:
            button.setMinimumHeight(36)

        return AdaptiveControlGrid(
            buttons,
            preferred_columns=len(buttons),
            spacing=10
        )

    def open_dashboard_filter(self, status):
        self.clear_library_filters()

        if status is not None:
            index = self.status_filter.findData(status)

            if index >= 0:
                self.status_filter.setCurrentIndex(index)

        self.show_library()

    def create_dashboard_stats(self):
        stats = get_library_stats([
            {"status": paper.get("status", "")}
            for paper in self.papers
        ])

        buttons = []

        for label, key, status in [
            ("Total Papers", "total", None),
            ("To Read", "to read", "to read"),
            ("Reading", "reading", "reading"),
            ("Completed", "read", "read")
        ]:
            button = QPushButton(
                f"{label}\n{stats[key]}"
            )

            button.setObjectName("dashboardStat")
            button.setMinimumHeight(85)

            button.setAccessibleName(
                f"{label}: {stats[key]} papers"
            )

            button.setCursor(
                Qt.CursorShape.PointingHandCursor
            )

            button.clicked.connect(
                lambda checked=False, value=status:
                    self.open_dashboard_filter(value)
            )

            buttons.append(button)

        return AdaptiveControlGrid(
            buttons,
            preferred_columns=4,
            spacing=12
        )

    def create_reading_section(self):
        section = QVBoxLayout()
        section.setSpacing(12)

        heading = QLabel("Continue Reading")
        heading.setObjectName("dashboardSection")
        section.addWidget(heading)

        currently_reading = get_currently_reading(
            self.papers
        )

        if not currently_reading:
            empty = QLabel("No papers currently being read.")
            empty.setObjectName("dashboardEmpty")
            empty.setWordWrap(True)
            section.addWidget(empty)

        for paper, entry in currently_reading:
            title = paper.get("title") or "Untitled"
            author = paper.get("author") or "Unknown Author"

            if entry:
                progress = (
                    entry.get("reading_progress")
                    or "Not recorded"
                )

                next_steps = (
                    entry.get("next_steps")
                    or "Not recorded"
                )

                last_session = (
                    entry.get("timestamp")
                    or "Unknown"
                )[:10]
            else:
                progress = "No journal entries yet"
                next_steps = "Not recorded"
                last_session = "Not recorded"

            details = QLabel(
                f"{title}\n"
                f"{author}\n\n"
                f"Last Session: {last_session}\n"
                f"Progress: {progress}\n"
                f"Next Steps: {next_steps}"
            )

            details.setTextFormat(
                Qt.TextFormat.PlainText
            )

            details.setWordWrap(True)
            details.setObjectName("readingDetails")

            section.addWidget(details)

            section.addWidget(
                self.create_dashboard_actions(
                    paper,
                    include_journal=True
                )
            )

            section.addSpacing(8)

        section.addStretch()

        return section

    def get_recent_activity(self, limit=5):
        activity = []

        for paper in self.papers:
            journal = paper.get("reading_journal", [])

            for entry in journal:
                timestamp = entry.get("timestamp")

                if not timestamp:
                    continue

                try:
                    activity_date = datetime.fromisoformat(
                        timestamp
                    )
                    sort_time = activity_date.timestamp()
                except (
                    ValueError,
                    TypeError,
                    OverflowError,
                    OSError
                ):
                    continue

                activity.append({
                    "paper": paper,
                    "entry": entry,
                    "date": activity_date,
                    "sort_time": sort_time
                })

        activity.sort(
            key=lambda item: item["sort_time"],
            reverse=True
        )

        return activity[:limit]

    def create_activity_section(self):
        section = QVBoxLayout()
        section.setSpacing(12)

        heading = QLabel("Recent Research Activity")
        heading.setObjectName("dashboardSection")
        heading.setWordWrap(True)

        section.addWidget(heading)

        activity = self.get_recent_activity()

        if not activity:
            empty = QLabel("No research activity yet.")
            empty.setObjectName("dashboardEmpty")
            empty.setWordWrap(True)
            section.addWidget(empty)

        for item in activity:
            paper = item["paper"]
            entry = item["entry"]
            activity_date = item["date"]

            title = paper.get("title") or "Untitled"

            date_text = activity_date.strftime(
                "%b %d, %Y - %I:%M %p"
            )

            progress = (
                entry.get("reading_progress")
                or entry.get("next_steps")
                or "Journal entry added"
            )

            preview = " ".join(progress.split())

            if len(preview) > 100:
                preview = preview[:97] + "..."

            details = QLabel(
                f"{date_text}\n"
                f"{title}\n\n"
                f"Reading Journal\n"
                f"{preview}"
            )

            details.setTextFormat(
                Qt.TextFormat.PlainText
            )

            details.setWordWrap(True)
            details.setObjectName("recentPaper")

            section.addWidget(details)

            journal_button = QPushButton("View Journal")
            journal_button.setMinimumHeight(36)

            journal_button.setAccessibleName(
                f"View journal for {title}"
            )

            journal_button.clicked.connect(
                lambda checked=False, selected=paper:
                    self.open_dashboard_paper(
                        selected,
                        open_journal=True
                    )
            )

            section.addWidget(
                journal_button,
                0,
                Qt.AlignmentFlag.AlignLeft
            )

            section.addSpacing(8)

        return section
 
    def create_recent_section(self):
        section = QVBoxLayout()
        section.setSpacing(12)

        heading = QLabel("Recently Added")
        heading.setObjectName("dashboardSection")
        section.addWidget(heading)

        recent_papers = get_recently_added(self.papers)

        if not recent_papers:
            empty = QLabel("No recently added papers.")
            empty.setObjectName("dashboardEmpty")
            empty.setWordWrap(True)
            section.addWidget(empty)

        for paper in recent_papers:
            title = paper.get("title") or "Untitled"
            date_added = paper.get("date_added") or "Unknown"

            recent = QLabel(
                f"{title}\n"
                f"Added: {date_added}"
            )

            recent.setTextFormat(
                Qt.TextFormat.PlainText
            )

            recent.setWordWrap(True)
            recent.setObjectName("recentPaper")

            section.addWidget(recent)

            section.addWidget(
                self.create_dashboard_actions(paper)
            )

            section.addSpacing(8)

        section.addSpacing(8)

        section.addLayout(
            self.create_activity_section()
        )
        section.addStretch()

        return section

    def refresh_dashboard(self):
        content = QWidget()
        content.setObjectName("dashboardContent")

        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(20)

        heading = QLabel("Research Dashboard")
        heading.setObjectName("dashboardHeading")
        layout.addWidget(heading)

        layout.addWidget(
            self.create_dashboard_stats()
        )

        columns = QHBoxLayout()
        columns.setSpacing(24)

        columns.addLayout(
            self.create_reading_section(), 65
        )

        columns.addLayout(
            self.create_recent_section(), 35
        )

        layout.addLayout(columns)

        self.dashboard_page.dashboard_columns = columns
        self.dashboard_page.setWidget(content)
        self.dashboard_page.update_dashboard_layout()

    def refresh_library(self):
        try:
            papers = load_papers()
        except (OSError, ValueError) as error:
            QMessageBox.critical(
                self,
                "Unable to Load Library",
                f"The library could not be loaded.\n\n{error}"
            )
            return

        self.library_table.selectionModel().clear()
        self.papers = papers
        self.display_library()
        self.refresh_dashboard()

    def sync_status_dropdown(self, dropdown, paper):
        status = paper.get("status") or ""

        with QSignalBlocker(dropdown):
            dropdown.clear()

            for value, label in STATUS_LABELS.items():
                dropdown.addItem(label, value)

            if status and dropdown.findData(status) == -1:
                dropdown.addItem(status, status)

            dropdown.setPlaceholderText("Not specified")
            dropdown.setCurrentIndex(dropdown.findData(status))

    def create_status_dropdown(
        self,
        paper,
        paper_index,
        refresh_table
    ):
        dropdown = QComboBox()

        dropdown.setAccessibleName(
            f"Reading status for {paper.get('title', 'Untitled')}"
        )

        dropdown.setToolTip("Change reading status")

        self.sync_status_dropdown(dropdown, paper)

        dropdown.activated.connect(
            lambda index: self.save_reading_status(
                paper,
                paper_index,
                dropdown,
                refresh_table
            )
        )

        return dropdown

    def save_reading_status(
        self,
        paper,
        paper_index,
        dropdown,
        refresh_table
    ):
        new_status = dropdown.currentData()

        if new_status == paper.get("status"):
            return

        if new_status not in STATUS_LABELS:
            self.sync_status_dropdown(dropdown, paper)
            return

        try:
            papers = load_papers()

            if (
                paper_index >= len(papers)
                or papers[paper_index] != paper
            ):
                self.sync_status_dropdown(dropdown, paper)

                QMessageBox.warning(
                    self,
                    "Library Changed",
                    "This paper has changed since it was opened. "
                    "Please reopen the library before changing its status."
                )
                return

            updated_paper = paper.copy()
            updated_paper["status"] = new_status

            papers[paper_index] = updated_paper

            save_papers(papers)

        except (OSError, ValueError) as error:
            self.sync_status_dropdown(dropdown, paper)

            QMessageBox.critical(
                self,
                "Unable to Save Reading Status",
                f"The reading status could not be saved.\n\n{error}"
            )
            return

        paper.update(updated_paper)

        if refresh_table:
            self.display_library()
            self.refresh_dashboard()

            table = self.library_table
            row = self.paper_order.index(paper_index)

            if table.isRowHidden(row):
                self.status_filter.setFocus()
            else:
                table.selectRow(row)
                table.cellWidget(row, 3).setFocus()

    def display_library(self):
        selected_paper = self.get_selected_library_paper()

        self.library_table.clearSelection()

        self.paper_order = list(range(len(self.papers)))

        if self.sort_column is not None:
            self.paper_order.sort(
                key=self.get_sort_value,
                reverse=self.sort_descending
            )

        self.library_table.setRowCount(len(self.papers))

        for row, paper_index in enumerate(self.paper_order):
            paper = self.papers[paper_index]
            title = paper.get("title", "")
            author = paper.get("author", "")
            year = str(paper.get("publication_year", ""))
            status_label = format_reading_status(paper)

            self.library_table.setItem(
                row, 0, QTableWidgetItem(title)
            )
            self.library_table.setItem(
                row, 1, QTableWidgetItem(author)
            )
            self.library_table.setItem(
                row, 2, QTableWidgetItem(year)
            )
            self.library_table.setItem(
                row, 3, QTableWidgetItem(status_label)
            )
            status_dropdown = self.create_status_dropdown(
                paper,
                paper_index,
                refresh_table=True
            )

            self.library_table.setCellWidget(
                row,
                3,
                status_dropdown
            )

        self.update_filter_options()
        self.search_library()

        if selected_paper is not None:
            for row, paper_index in enumerate(self.paper_order):
                if self.papers[paper_index] is selected_paper:
                    if not self.library_table.isRowHidden(row):
                        self.library_table.selectRow(row)
                    break

    def setup_library_preview(self):
        self.preview_panel = QFrame()
        self.preview_panel.setObjectName("libraryPreview")

        preview_layout = QVBoxLayout(self.preview_panel)
        preview_layout.setContentsMargins(16, 16, 16, 16)
        preview_layout.setSpacing(12)

        heading = QLabel("Paper Preview")
        heading.setObjectName("previewHeading")
        preview_layout.addWidget(heading)

        self.preview_title = QLabel()
        self.preview_title.setObjectName("previewTitle")
        self.preview_title.setWordWrap(True)
        self.preview_title.setTextFormat(
            Qt.TextFormat.PlainText
        )

        preview_layout.addWidget(self.preview_title)

        self.preview_metadata = QLabel()
        self.preview_metadata.setObjectName("previewMetadata")
        self.preview_metadata.setWordWrap(True)
        self.preview_metadata.setTextFormat(
            Qt.TextFormat.PlainText
        )

        preview_layout.addWidget(self.preview_metadata)

        self.preview_content = QTextEdit()
        self.preview_content.setObjectName("previewContent")
        self.preview_content.setReadOnly(True)
        self.preview_content.setTabChangesFocus(True)
        self.preview_content.setAccessibleName(
            "Selected paper information"
        )

        preview_layout.addWidget(self.preview_content, 1)

        self.preview_open_button = QPushButton("Open Paper")
        self.preview_pdf_button = QPushButton("Read PDF")

        self.preview_open_button.setMinimumHeight(36)
        self.preview_pdf_button.setMinimumHeight(36)

        self.preview_open_button.clicked.connect(
            lambda: self.open_preview_paper()
        )

        self.preview_pdf_button.clicked.connect(
            lambda: self.open_preview_paper(open_pdf=True)
        )

        preview_actions = AdaptiveControlGrid(
            [
                self.preview_open_button,
                self.preview_pdf_button
            ],
            preferred_columns=2
        )

        preview_layout.addWidget(preview_actions)

        self.library_splitter = LibrarySplitter()
        self.library_splitter.setObjectName("librarySplitter")
        self.library_splitter.setChildrenCollapsible(False)
        self.library_splitter.setHandleWidth(6)

        self.library_splitter.addWidget(self.library_table)
        self.preview_scroll = QScrollArea()
        self.preview_scroll.setObjectName("previewScroll")
        self.preview_scroll.setAccessibleName("Paper preview")
        self.preview_scroll.setWidgetResizable(True)
        self.preview_scroll.setFrameShape(
            QFrame.Shape.NoFrame
        )
        self.preview_scroll.setMinimumHeight(110)
        self.preview_scroll.setWidget(self.preview_panel)

        self.library_table.setMinimumHeight(160)

        self.library_splitter.addWidget(self.preview_scroll)

        self.library_splitter.setStretchFactor(0, 65)
        self.library_splitter.setStretchFactor(1, 35)
        self.library_splitter.setSizes([650, 350])

        self.workspace_layout.addWidget(
            self.library_splitter, 1
        )

        self.library_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        self.library_table.itemSelectionChanged.connect(
            self.update_library_preview
        )

        self.preview_toggle.clicked.connect(
            self.toggle_library_preview
        )

        settings = QSettings("MG Design", "Noetic Margins")

        self.preview_visible = settings.value(
            "library/preview_visible",
            True,
            type=bool
        )

        self.apply_preview_visibility()

    def apply_preview_visibility(self):
        self.preview_scroll.setVisible(self.preview_visible)

        if self.preview_visible:
            self.preview_toggle.setText("Hide Preview")
        else:
            self.preview_toggle.setText("Show Preview")

        self.update_library_preview()

    def toggle_library_preview(self):
        self.preview_visible = not self.preview_visible

        self.settings.setValue(
            "library/preview_visible",
            self.preview_visible
        )

        self.apply_preview_visibility()

    def get_selected_library_paper(self):
        selected_rows = (
            self.library_table.selectionModel().selectedRows()
        )

        if not selected_rows:
            return None

        row = selected_rows[0].row()

        if row < 0 or row >= len(self.paper_order):
            return None

        if self.library_table.isRowHidden(row):
            return None

        paper_index = self.paper_order[row]

        if paper_index >= len(self.papers):
            return None

        return self.papers[paper_index]

    def clear_library_preview(self):
        self.preview_title.setText("No paper selected")
        self.preview_metadata.clear()

        self.preview_content.setPlainText(
            "Select a paper to preview its information."
        )

        self.preview_open_button.setEnabled(False)
        self.preview_pdf_button.setEnabled(False)
        self.preview_pdf_button.setToolTip("")

    def update_library_preview(self):
        paper = self.get_selected_library_paper()

        if paper is None:
            self.clear_library_preview()
            return

        title = paper.get("title") or "Untitled"
        author = paper.get("author") or "Unknown Author"
        year = paper.get("publication_year") or "Unknown"
        status = format_reading_status(paper) or "Unknown"

        self.preview_title.setText(title)

        self.preview_metadata.setText(
            f"{author} ({year})\n{status}"
        )

        tags = ", ".join(get_paper_tags(paper))

        sections = [
            ("Tags", tags),
            ("Date Added", paper.get("date_added")),
            ("DOI", paper.get("doi")),
            ("Source URL", paper.get("source_url")),
            (
                "One-Sentence Takeaway",
                paper.get("one_sentence_takeaway")
            ),
            ("Personal Notes", paper.get("notes"))
        ]

        journal = paper.get("reading_journal", [])

        if journal:
            latest_entry = journal[-1]

            sections.extend([
                (
                    "Latest Reading Progress",
                    latest_entry.get("reading_progress")
                ),
                (
                    "Next Steps",
                    latest_entry.get("next_steps")
                )
            ])

        content = []

        for label, value in sections:
            if value and str(value).strip():
                content.append(
                    f"<p><b>{escape(label)}</b><br>"
                    f"{escape(str(value)).replace(chr(10), '<br>')}</p>"
                )

        if content:
            self.preview_content.setHtml(
                "".join(content)
            )
        else:
            self.preview_content.setPlainText(
                "No additional research information yet."
            )

        self.preview_open_button.setEnabled(True)

        pdf_path = paper.get("pdf_path") or ""

        pdf_available = (
            pdf_path.lower().endswith(".pdf")
            and pdf_file_exists(pdf_path)
        )

        self.preview_pdf_button.setEnabled(pdf_available)

        if pdf_available:
            self.preview_pdf_button.setToolTip(
                "Open PDF Reader"
            )
        else:
            self.preview_pdf_button.setToolTip(
                "No PDF file available"
            )

    def open_preview_paper(self, open_pdf=False):
        paper = self.get_selected_library_paper()

        if paper is None:
            return

        self.open_dashboard_paper(
            paper,
            open_pdf=open_pdf
        )

    def get_sort_value(self, paper_index):
        paper = self.papers[paper_index]

        if self.sort_column == 0:
            return (paper.get("title") or "").casefold()

        if self.sort_column == 1:
            return (paper.get("author") or "").casefold()

        if self.sort_column == 2:
            return int(paper.get("publication_year") or 0)

        if self.sort_column == 3:
            status_order = {
                "To Read": 0,
                "Reading": 1,
                "Completed": 2
            }

            status = format_reading_status(paper)
            return status_order.get(status, 3)

        return paper_index

    def sort_library(self, column):
        if column not in (0, 1, 2, 3):
            header = self.library_table.horizontalHeader()

            if self.sort_column is not None:
                direction = (
                    Qt.SortOrder.DescendingOrder
                    if self.sort_descending
                    else Qt.SortOrder.AscendingOrder
                )

                header.setSortIndicator(self.sort_column, direction)

            return

        if self.sort_column == column:
            self.sort_descending = not self.sort_descending
        else:
            self.sort_column = column
            self.sort_descending = False

        header = self.library_table.horizontalHeader()

        if self.sort_descending:
            direction = Qt.SortOrder.DescendingOrder
        else:
            direction = Qt.SortOrder.AscendingOrder

        header.setSortIndicator(column, direction)
        header.setSortIndicatorShown(True)

        self.display_library()


    def update_filter_options(self):
        tags = set()
        years = set()

        for paper in self.papers:
            for tag in get_paper_tags(paper):
                if tag and tag.strip():
                    tags.add(tag.strip().casefold())

            year = paper.get("publication_year")

            if year:
                years.add(int(year))

        for dropdown, options in [
            (self.tag_filter, sorted(tags)),
            (self.year_filter, sorted(years, reverse=True))
        ]:
            previous_value = dropdown.currentData()

            with QSignalBlocker(dropdown):
                while dropdown.count() > 1:
                    dropdown.removeItem(1)

                for option in options:
                    dropdown.addItem(str(option), option)

                index = dropdown.findData(previous_value)
                dropdown.setCurrentIndex(max(0, index))

    def clear_library_filters(self):
        with QSignalBlocker(self.library_search):
            self.library_search.clear()

        for dropdown in [
            self.status_filter,
            self.tag_filter,
            self.year_filter
        ]:
            with QSignalBlocker(dropdown):
                dropdown.setCurrentIndex(0)

        self.search_library()

    def search_library(self):
        search_text = self.library_search.text().strip()

        status = self.status_filter.currentData()
        tag = self.tag_filter.currentData()
        year = self.year_filter.currentData()

        total_papers = len(self.papers)
        matching_count = 0

        self.library_table.setColumnHidden(4, not search_text)

        for row, paper_index in enumerate(self.paper_order):
            paper = self.papers[paper_index]

            matches = []
            visible = True

            if status and paper.get("status") != status:
                visible = False

            if visible and year is not None:
                if str(paper.get("publication_year")) != str(year):
                    visible = False

            if visible and tag:
                paper_tags = [
                    value.strip().casefold()
                    for value in get_paper_tags(paper)
                    if value
                ]

                if tag not in paper_tags:
                    visible = False

            if visible and search_text:
                matches = find_search_matches(paper, search_text)
                visible = bool(matches)

            self.library_table.setRowHidden(row, not visible)

            if visible:
                matching_count += 1

                if matches:
                    match_text = ", ".join(matches)
                    match_item = QTableWidgetItem(match_text)
                    match_item.setToolTip(match_text)

                    self.library_table.setItem(row, 4, match_item)

        filters_active = bool(
            search_text or status or tag or year is not None
        )

        if filters_active:
            self.search_result_count.setText(
                f"Showing {matching_count} of {total_papers} papers"
            )
        else:
            self.search_result_count.setText(
                f"Total papers: {total_papers}"
            )

        self.clear_filters_button.setEnabled(filters_active)

        self.update_library_preview()

    def create_overview_tab(self, paper):
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        form = QFormLayout()
        form.setSpacing(12)

        tags = get_paper_tags(paper)

        fields = [
            ("Publication Year", paper.get("publication_year")),
            ("Date Added", paper.get("date_added")),
            ("DOI", paper.get("doi")),
            ("Source URL", paper.get("source_url")),
            ("Tags", ", ".join(tags)),
            ("PDF Path", paper.get("pdf_path")),
        ]

        for label, value in fields:
            value_label = QLabel(str(value or "Not provided"))
            value_label.setTextFormat(Qt.TextFormat.PlainText)
            value_label.setWordWrap(True)
            value_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )

            form.addRow(f"{label}:", value_label)

        layout.addLayout(form)

        notes_heading = QLabel("Personal Notes")
        notes_heading.setStyleSheet("""
            font-size: 16px;
            font-weight: bold;
        """)

        layout.addWidget(notes_heading)

        notes = QLabel(paper.get("notes") or "No notes yet.")
        notes.setObjectName("researchProse")
        notes.setTextFormat(Qt.TextFormat.PlainText)
        notes.setWordWrap(True)
        notes.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        layout.addWidget(notes)
        layout.addStretch()

        scroll_area.setWidget(content)

        return scroll_area

    def create_response_tab(self, paper, row, questions, numbered=False):
        stack = QStackedWidget()

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        answer_labels = {}

        for number, (field_key, question) in enumerate(questions, start=1):
            question_text = question.strip()

            if numbered:
                question_text = f"{number}. {question_text}"

            question_label = QLabel(question_text)
            question_label.setWordWrap(True)

            question_label.setObjectName("researchQuestion")

            layout.addWidget(question_label)

            answer = paper.get(field_key) or "Not answered yet."

            answer_label = QLabel(answer)
            answer_label.setObjectName("researchProse")
            answer_label.setTextFormat(Qt.TextFormat.PlainText)
            answer_label.setWordWrap(True)

            answer_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )

            layout.addWidget(answer_label)
            answer_labels[field_key] = answer_label

        edit_button = QPushButton("Edit Responses")
        layout.addWidget(edit_button)

        layout.addStretch()

        scroll_area.setWidget(content)
        stack.addWidget(scroll_area)

        edit_page = QWidget()
        page_layout = QVBoxLayout(edit_page)

        edit_scroll = QScrollArea()
        edit_scroll.setWidgetResizable(True)

        edit_content = QWidget()
        edit_layout = QVBoxLayout(edit_content)
        edit_layout.setContentsMargins(20, 20, 20, 20)
        edit_layout.setSpacing(12)

        answer_inputs = {}

        for number, (field_key, question) in enumerate(questions, start=1):
            question_text = question.strip()

            if numbered:
                question_text = f"{number}. {question_text}"

            question_label = QLabel(question_text)
            question_label.setWordWrap(True)

            question_label.setObjectName("researchQuestion")

            edit_layout.addWidget(question_label)

            answer_input = QTextEdit()
            answer_input.setAccessibleName(question_label.text())
            answer_input.setObjectName("researchResponse")
            answer_input.setAcceptRichText(False)
            answer_input.setTabChangesFocus(True)
            answer_input.setFixedHeight(100)
            answer_input.setPlaceholderText("Enter your response...")

            edit_layout.addWidget(answer_input)

            answer_inputs[field_key] = answer_input

        edit_layout.addStretch()

        edit_scroll.setWidget(edit_content)
        page_layout.addWidget(edit_scroll)

        button_layout = QHBoxLayout()

        save_button = QPushButton("Save Responses")
        cancel_button = QPushButton("Cancel")

        button_layout.addStretch()
        button_layout.addWidget(cancel_button)
        button_layout.addWidget(save_button)

        page_layout.addLayout(button_layout)

        stack.addWidget(edit_page)

        editor = (
            "review"
            if questions is REVIEW_QUESTIONS
            else "discovery"
        )

        drafts = DraftTracker(
            stack, paper, editor, answer_inputs
        )
        def start_editing():
            for field_key, answer_input in answer_inputs.items():
                answer_input.setPlainText(
                    paper.get(field_key) or ""
                )

            drafts.reset()
            stack.setCurrentIndex(1)
            edit_scroll.verticalScrollBar().setValue(0)
            next(iter(answer_inputs.values())).setFocus()

        def has_unsaved_changes():
            if stack.currentIndex() != 1:
                return False

            for field_key, answer_input in answer_inputs.items():
                original_answer = paper.get(field_key) or ""
                current_answer = answer_input.toPlainText()

                if current_answer != original_answer:
                    return True

            return False

        stack.has_unsaved_changes = has_unsaved_changes

        def cancel_editing():
            if has_unsaved_changes():
                if not confirm_discard_changes(stack):
                    return

            stack.setCurrentIndex(0)
            drafts.reset()

        def save_responses():
            updated_paper = paper.copy()
            drafts.flush()

            for field_key, answer_input in answer_inputs.items():
                updated_paper[field_key] = (
                    answer_input.toPlainText().strip()
                )

            try:
                papers = load_papers()

                if row >= len(papers) or papers[row] != paper:
                    QMessageBox.warning(
                        stack,
                        "Library Changed",
                        "This paper has changed since it was opened. "
                        "Your responses have not been saved."
                    )
                    return

                papers[row] = updated_paper
                save_papers(papers)

            except (OSError, ValueError) as error:
                QMessageBox.critical(
                    stack,
                    "Unable to Save Responses",
                    f"Your responses could not be saved.\n\n{error}"
                )
                return

            paper.update(updated_paper)
            drafts.reset()

            for field_key, answer_label in answer_labels.items():
                answer_label.setText(
                    paper.get(field_key) or "Not answered yet."
                )

            stack.setCurrentIndex(0)

            QMessageBox.information(
                stack,
                "Responses Saved",
                "Your responses have been saved."
            )

        edit_button.clicked.connect(start_editing)
        save_button.clicked.connect(save_responses)
        cancel_button.clicked.connect(cancel_editing)

        return stack

    def create_journal_tab(self, paper, row):
        tab = QWidget()
        tab_layout = QVBoxLayout(tab)

        add_entry_button = QPushButton("+ Add Journal Entry")
        add_entry_button.setMinimumHeight(38)

        tab_layout.addWidget(add_entry_button)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)

        tab_layout.addWidget(scroll_area)

        def refresh_journal():
            content = self.create_journal_content(paper)
            scroll_area.setWidget(content)
            scroll_area.verticalScrollBar().setValue(0)

        def add_entry():
            result = self.open_journal_entry_dialog(tab, row)

            if result == QDialog.DialogCode.Accepted:
                refresh_journal()

        add_entry_button.clicked.connect(add_entry)

        refresh_journal()

        return tab

    def create_journal_content(self, paper):
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        journal = paper.get("reading_journal", [])

        if not journal:
            empty_label = QLabel("No journal entries yet.")
            layout.addWidget(empty_label)

        for number, entry in reversed(list(enumerate(journal, start=1))):
            timestamp = entry.get("timestamp", "Unknown")
            timestamp = timestamp.replace("T", " ")

            entry_heading = QLabel(
                f"Entry {number} - {timestamp}"
            )

            entry_heading.setStyleSheet("""
                font-size: 17px;
                font-weight: bold;
            """)

            layout.addWidget(entry_heading)

            for field_key, question in READING_QUESTIONS:
                answer = entry.get(field_key, "")

                if not answer:
                    continue

                field_name = field_key.replace("_", " ").title()

                field_label = QLabel(field_name)
                field_label.setStyleSheet("font-weight: bold;")

                layout.addWidget(field_label)

                answer_label = QLabel(answer)
                answer_label.setObjectName("researchProse")
                answer_label.setTextFormat(Qt.TextFormat.PlainText)
                answer_label.setWordWrap(True)

                answer_label.setTextInteractionFlags(
                    Qt.TextInteractionFlag.TextSelectableByMouse
                )

                layout.addWidget(answer_label)

            separator = QFrame()
            separator.setFrameShape(QFrame.Shape.HLine)
            layout.addWidget(separator)

        layout.addStretch()

        return content

    def open_journal_entry_dialog(self, parent, row):
        paper = self.papers[row]

        dialog = ProtectedDialog(parent)
        dialog.setWindowTitle("Add Journal Entry")
        dialog.resize(650, 650)
        theme = get_theme(self.theme_selector.currentData())

        dialog.setStyleSheet(
            get_research_stylesheet(theme)
            + get_notebook_typography(
                self.notebook_scale
            )
        )

        layout = QVBoxLayout(dialog)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)

        content = QWidget()
        form_layout = QVBoxLayout(content)
        form_layout.setContentsMargins(16, 16, 16, 16)
        form_layout.setSpacing(12)

        answer_inputs = {}

        for field_key, question in READING_QUESTIONS:
            question_label = QLabel(question.strip())
            question_label.setWordWrap(True)

            question_label.setObjectName("researchQuestion")

            form_layout.addWidget(question_label)

            answer_input = QTextEdit()
            answer_input.setAccessibleName(question_label.text())
            answer_input.setObjectName("researchResponse")
            answer_input.setAcceptRichText(False)
            answer_input.setTabChangesFocus(True)
            answer_input.setFixedHeight(100)
            answer_input.setPlaceholderText("Enter your response...")

            form_layout.addWidget(answer_input)

            answer_inputs[field_key] = answer_input

        scroll_area.setWidget(content)
        layout.addWidget(scroll_area)

        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )

        save_button = button_box.button(
            QDialogButtonBox.StandardButton.Save
        )

        save_button.setText("Save Entry")

        drafts = DraftTracker(
            dialog, paper, "journal", answer_inputs
        )

        def has_unsaved_changes():
            return any(
                answer_input.toPlainText().strip()
                for answer_input in answer_inputs.values()
            )

        dialog.has_unsaved_changes = has_unsaved_changes

        def save_entry():
            entry = {}

            for field_key, answer_input in answer_inputs.items():
                answer = answer_input.toPlainText().strip()

                if answer:
                    entry[field_key] = answer

            if not entry:
                QMessageBox.warning(
                    dialog,
                    "Empty Journal Entry",
                    "Please answer at least one question."
                )
                return
            
            drafts.flush()
            if drafts.previous is not None:
                if draft_recovery.journal_already_saved(
                    paper,
                    drafts.previous
                ):
                    QMessageBox.information(
                        dialog,
                        "Journal Entry Already Saved",
                        "This journal entry has already been "
                        "saved. No duplicate was created."
                    )
                    return

                entry["recovery_id"] = (
                    draft_recovery.journal_recovery_id(
                        drafts.previous
                    )
                )

            entry["timestamp"] = datetime.now().isoformat(
                timespec="seconds"
            )

            updated_paper = paper.copy()
            journal = paper.get("reading_journal", []).copy()

            journal.append(entry)
            updated_paper["reading_journal"] = journal

            try:
                papers = load_papers()

                if row >= len(papers) or papers[row] != paper:
                    QMessageBox.warning(
                        dialog,
                        "Library Changed",
                        "This paper has changed since it was opened. "
                        "Your journal entry has not been saved."
                    )
                    return

                papers[row] = updated_paper
                save_papers(papers)

            except (OSError, ValueError) as error:
                QMessageBox.critical(
                    dialog,
                    "Unable to Save Entry",
                    f"Your entry could not be saved.\n\n{error}"
                )
                return

            paper.update(updated_paper)
            drafts.reset()

            QMessageBox.information(
                dialog,
                "Entry Saved",
                "Your journal entry has been saved."
            )

            dialog.accept()

        button_box.accepted.connect(save_entry)
        button_box.rejected.connect(dialog.reject)

        layout.addWidget(button_box)

        next(iter(answer_inputs.values())).setFocus()

        result = dialog.exec()
        drafts.reset()
        dialog.deleteLater()

        return result

    def open_attached_pdf(self, paper):
        pdf_path = paper.get("pdf_path") or ""

        if not pdf_path:
            QMessageBox.warning(
                self,
                "No PDF Attached",
                "This paper does not have an attached PDF."
            )
            return

        if not pdf_path.lower().endswith(".pdf"):
            QMessageBox.warning(
                self,
                "Invalid File Type",
                "The attached file must be a PDF."
            )
            return

        if not pdf_file_exists(pdf_path):
            QMessageBox.warning(
                self,
                "PDF Not Found",
                "The attached PDF could not be found."
            )
            return

        full_path = os.path.join(PROJECT_DIR, pdf_path)

        try:
            os.startfile(full_path)
        except OSError as error:
            QMessageBox.critical(
                self,
                "Unable to Open PDF",
                f"The PDF could not be opened.\n\n{error}"
            )

    def create_pdf_reader_tab(self, paper):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        pdf_path = paper.get("pdf_path") or ""

        if not pdf_path or not pdf_file_exists(pdf_path):
            layout.addWidget(QLabel("No PDF available."))
            return tab

        full_path = os.path.join(PROJECT_DIR, pdf_path)

        document = QPdfDocument(tab)
        error = document.load(full_path)

        if error != QPdfDocument.Error.None_:
            layout.addWidget(QLabel("Unable to load PDF."))
            return tab

        viewer = PdfViewer(tab)
        viewer.setDocument(document)
        viewer.setPageMode(QPdfView.PageMode.MultiPage)
        viewer.setZoomMode(QPdfView.ZoomMode.FitToWidth)

        navigator = viewer.pageNavigator()

        navigation_layout = QHBoxLayout()

        previous_button = QPushButton("Previous Page")
        next_button = QPushButton("Next Page")
        page_counter = QLabel()
        page_counter.setObjectName("pdfCounter")

        navigation_layout.addStretch()
        navigation_layout.addWidget(previous_button)
        navigation_layout.addWidget(page_counter)
        navigation_layout.addWidget(next_button)
        navigation_layout.addStretch()

        zoom_out_button = QPushButton("\u2212")
        zoom_in_button = QPushButton("+")
        zoom_label = QLabel("100%")
        zoom_label.setObjectName("pdfCounter")
        fit_width_button = QPushButton("Fit Width")
        fit_page_button = QPushButton("Fit Page")

        for button in [zoom_out_button, zoom_in_button]:
            button.setObjectName("zoomButton")
            button.setFixedSize(36, 36)
        zoom_label.setFixedWidth(60)
        zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        zoom_out_button.setToolTip("Zoom Out")
        zoom_in_button.setToolTip("Zoom In")

        zoom_layout = QHBoxLayout()

        zoom_layout.addWidget(zoom_out_button)
        zoom_layout.addWidget(zoom_label)
        zoom_layout.addWidget(zoom_in_button)
        zoom_layout.addWidget(fit_width_button)
        zoom_layout.addWidget(fit_page_button)

        pdf_toolbar = create_adaptive_toolbar(
            navigation_layout,
            zoom_layout,
            self.screen()
        )

        layout.addLayout(pdf_toolbar)

        def get_current_zoom():
            if viewer.zoomMode() == QPdfView.ZoomMode.Custom:
                return viewer.zoomFactor()

            page = navigator.currentPage()
            page_size = document.pagePointSize(page)
            margins = viewer.documentMargins()

            width = (
                viewer.viewport().width()
                - margins.left()
                - margins.right()
            )

            height = (
                viewer.viewport().height()
                - margins.top()
                - margins.bottom()
            )

            scale = viewer.logicalDpiX() / 72

            width_zoom = width / (page_size.width() * scale)
            height_zoom = height / (page_size.height() * scale)

            if viewer.zoomMode() == QPdfView.ZoomMode.FitToWidth:
                return width_zoom

            return min(width_zoom, height_zoom)

        def update_zoom_label():
            zoom = get_current_zoom()
            zoom_label.setText(f"{zoom:.0%}")

            zoom_out_button.setEnabled(zoom > 0.25)
            zoom_in_button.setEnabled(zoom < 4.0)

        def change_zoom(multiplier):
            page = navigator.currentPage()

            zoom = get_current_zoom() * multiplier
            zoom = max(0.25, min(zoom, 4.0))

            viewer.setZoomMode(QPdfView.ZoomMode.Custom)
            viewer.setZoomFactor(zoom)

            def restore_zoom_page():
                if navigator.currentPage() != page:
                    navigator.jump(page, QPointF())

            QTimer.singleShot(0, viewer, restore_zoom_page)

            update_zoom_label()

        def fit_width():
            viewer.setZoomMode(QPdfView.ZoomMode.FitToWidth)
            update_zoom_label()

        def fit_page():
            viewer.setZoomMode(QPdfView.ZoomMode.FitInView)
            update_zoom_label()

        def update_navigation():
            current_page = navigator.currentPage()
            total_pages = document.pageCount()

            page_counter.setText(
                f"{current_page + 1} / {total_pages}"
            )

            previous_button.setEnabled(current_page > 0)
            next_button.setEnabled(current_page < total_pages - 1)

        previous_button.clicked.connect(
            lambda: navigator.jump(
                navigator.currentPage() - 1, QPointF()
            )
        )

        next_button.clicked.connect(
            lambda: navigator.jump(
                navigator.currentPage() + 1, QPointF()
            )
        )

        navigator.currentPageChanged.connect(update_navigation)

        zoom_in_button.clicked.connect(
            lambda: change_zoom(1.25)
        )

        zoom_out_button.clicked.connect(
            lambda: change_zoom(0.8)
        )

        fit_width_button.clicked.connect(fit_width)
        fit_page_button.clicked.connect(fit_page)

        navigator.currentPageChanged.connect(update_zoom_label)
        viewer.zoomFactorChanged.connect(update_zoom_label)

        viewer.resized.connect(update_zoom_label)
        update_zoom_label()

        update_navigation()

        settings = QSettings("MG Design", "Noetic Margins")
        path = os.path.normcase(os.path.abspath(full_path))
        page_key = "reading/pages/" + path.encode().hex()

        def save_page(page):
            if viewer.isVisible() and page >= 0:
                settings.setValue(page_key, page)

        def restore_page():
            page = settings.value(page_key, 0, type=int)

            if 0 < page < document.pageCount():
                navigator.jump(page, QPointF())

            navigator.currentPageChanged.connect(save_page)

        viewer.first_shown.connect(restore_page)

        layout.addWidget(viewer)

        return tab

    def create_pdf_text_tab(self, paper, row):
        theme = get_theme(self.theme_selector.currentData())
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        extracted_text = paper.get("extracted_text") or ""
        pdf_path = paper.get("pdf_path") or ""

        heading = QLabel("Extracted PDF Text")
        heading.setStyleSheet("""
            font-size: 17px;
            font-weight: bold;
        """)

        layout.addWidget(heading)

        controls_layout = QHBoxLayout()

        open_pdf_button = QPushButton("Open PDF")
        open_pdf_button.setMinimumHeight(36)

        open_pdf_button.clicked.connect(
            lambda: self.open_attached_pdf(paper)
        )

        controls_layout.addWidget(open_pdf_button)
        extract_button = QPushButton("Extract Text")
        extract_button.setMinimumHeight(36)

        extract_button.setEnabled(
            not bool(extracted_text.strip())
        )

        controls_layout.addWidget(extract_button)
        refresh_button = QPushButton("Refresh Text")
        refresh_button.setMinimumHeight(36)

        refresh_button.setEnabled(
            bool(extracted_text.strip())
        )

        controls_layout.addWidget(refresh_button)
        controls_layout.addStretch()

        layout.addLayout(controls_layout)

        search_layout = QHBoxLayout()

        search_input = QLineEdit()
        search_input.setPlaceholderText("Search within paper...")
        search_input.setClearButtonEnabled(True)
        search_input.setMinimumHeight(34)

        previous_button = QPushButton("Previous")
        next_button = QPushButton("Next")

        previous_button.setEnabled(False)
        next_button.setEnabled(False)

        previous_button.setAutoDefault(False)
        next_button.setAutoDefault(False)

        match_label = QLabel("")
        match_label.setObjectName("matchCounter")
        match_label.setMinimumWidth(90)

        search_layout.addWidget(search_input, 1)
        search_layout.addWidget(previous_button)
        search_layout.addWidget(next_button)
        search_layout.addWidget(match_label)

        layout.addLayout(search_layout)

        text_viewer = QPlainTextEdit()
        text_viewer.setReadOnly(True)
        text_viewer.setTabChangesFocus(True)

        if extracted_text.strip():
            text_viewer.setPlainText(extracted_text)

        elif pdf_path:
            text_viewer.setPlaceholderText(
                "This paper has a PDF path, but no extracted text "
                "has been saved yet."
            )

        else:
            text_viewer.setPlaceholderText(
                "No PDF is attached to this paper."
            )

        layout.addWidget(text_viewer)
        active_highlighter = ActiveMatchHighlighter(
            text_viewer.document()
        )
        matches = []
        current_match = -1

        def highlight_matches():
            selections = []

            for index, cursor in enumerate(matches):
                selection = QTextEdit.ExtraSelection()
                selection.cursor = cursor

                if index == current_match:
                    background = QColor(theme["search_active"])
                    foreground = QColor(theme["search_active_text"])
                else:
                    background = QColor(theme["search_match"])
                    foreground = QColor(theme["search_match_text"])

                selection.format.setBackground(background)
                selection.format.setForeground(foreground)

                selections.append(selection)

            text_viewer.setExtraSelections(selections)
            active_highlighter.set_match(matches[current_match])

        def show_match():
            if not matches:
                return

            cursor = QTextCursor(matches[current_match])
            cursor.clearSelection()

            text_viewer.setTextCursor(cursor)
            text_viewer.ensureCursorVisible()

            highlight_matches()

            match_label.setText(
                f"{current_match + 1} of {len(matches)}"
            )

        def search_document():
            nonlocal current_match

            matches.clear()
            text_viewer.setExtraSelections([])
            active_highlighter.set_match(None)
            current_match = -1

            cursor = text_viewer.textCursor()
            cursor.clearSelection()
            text_viewer.setTextCursor(cursor)

            search_term = search_input.text().strip()

            previous_button.setEnabled(False)
            next_button.setEnabled(False)

            if not search_term:
                match_label.setText("")
                return

            document = text_viewer.document()
            cursor = document.find(search_term)

            while not cursor.isNull():
                matches.append(cursor)
                cursor = document.find(search_term, cursor)

            if not matches:
                match_label.setText("No matches")
                return

            current_match = 0

            previous_button.setEnabled(True)
            next_button.setEnabled(True)

            show_match()

        def next_match():
            nonlocal current_match

            if matches:
                current_match = (current_match + 1) % len(matches)
                show_match()

        def previous_match():
            nonlocal current_match

            if matches:
                current_match = (current_match - 1) % len(matches)
                show_match()

        search_input.textChanged.connect(search_document)
        next_button.clicked.connect(next_match)
        previous_button.clicked.connect(previous_match)
  

        def focus_search():
            search_input.setFocus()
            search_input.selectAll()

        def clear_search():
            search_input.clear()
            text_viewer.setFocus()

        find_shortcut = QShortcut(
            QKeySequence.StandardKey.Find, tab
        )
        find_shortcut.activated.connect(focus_search)

        for key, action in [
            ("Return", next_match),
            ("Enter", next_match),
            ("Shift+Return", previous_match),
            ("Shift+Enter", previous_match),
            ("Escape", clear_search),
        ]:
            shortcut = QShortcut(
                QKeySequence(key), search_input
            )
            shortcut.setContext(
                Qt.ShortcutContext.WidgetShortcut
            )
            shortcut.activated.connect(action)

        def extract_text():
            if not pdf_path:
                QMessageBox.warning(
                    tab,
                    "No PDF Attached",
                    "Please attach a PDF before extracting text."
                )
                return

            if not pdf_path.lower().endswith(".pdf"):
                QMessageBox.warning(
                    tab,
                    "Invalid File Type",
                    "The attached file must be a PDF."
                )
                return

            if not pdf_file_exists(pdf_path):
                QMessageBox.warning(
                    tab,
                    "PDF Not Found",
                    "The attached PDF could not be found."
                )
                return

            try:
                text = extract_pdf_text(pdf_path)

            except Exception as error:
                QMessageBox.critical(
                    tab,
                    "Extraction Failed",
                    f"Unable to extract PDF text.\n\n{error}"
                )
                return

            if not text.strip():
                QMessageBox.warning(
                    tab,
                    "No Text Found",
                    "No readable text was found. "
                    "This PDF may contain scanned images."
                )
                return

            updated_paper = paper.copy()
            updated_paper["extracted_text"] = text

            try:
                papers = load_papers()

                if row >= len(papers) or papers[row] != paper:
                    QMessageBox.warning(
                        tab,
                        "Library Changed",
                        "This paper has changed since it was opened. "
                        "The extracted text has not been saved."
                    )
                    return

                papers[row] = updated_paper
                save_papers(papers)

            except (OSError, ValueError) as error:
                QMessageBox.critical(
                    tab,
                    "Unable to Save Text",
                    f"Extracted text could not be saved.\n\n{error}"
                )
                return

            paper.update(updated_paper)
            text_viewer.setPlainText(text)
            search_document()
            extract_button.setEnabled(False)
            refresh_button.setEnabled(True)

            QMessageBox.information(
                tab,
                "Extraction Complete",
                f"Successfully extracted and saved "
                f"{len(text):,} characters."
            )

        def refresh_text():
            answer = QMessageBox.question(
                tab,
                "Refresh PDF Text",
                "This will replace the previously extracted text "
                "with a new extraction from the attached PDF.\n\n"
                "Your personal notes and research responses "
                "will not be changed.\n\n"
                "Do you want to continue?",
                QMessageBox.StandardButton.Yes |
                QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )

            if answer != QMessageBox.StandardButton.Yes:
                return

            extract_text()

        extract_button.clicked.connect(extract_text)
        refresh_button.clicked.connect(refresh_text)

        return tab

    def create_notes_tab(self, paper, row):
        tab = QWidget()

        layout = QVBoxLayout(tab)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        heading = QLabel("Personal Notes")

        heading.setStyleSheet("""
            font-size: 18px;
            font-weight: bold;
        """)

        layout.addWidget(heading)

        notes_editor = QPlainTextEdit()
        notes_editor.setAccessibleName("Personal notes")
        notes_editor.setTabChangesFocus(True)

        notes_editor.setPlaceholderText(
            "Write your personal notes here..."
        )

        notes_editor.setPlainText(
            paper.get("notes") or ""
        )

        notes_editor.setObjectName("personalNotes")

        layout.addWidget(notes_editor, 1)

        controls_layout = QHBoxLayout()

        save_status = QLabel("Saved")
        tab.save_status = save_status

        save_button = QPushButton("Save Notes")
        save_button.setMinimumHeight(36)
        save_button.setEnabled(False)

        controls_layout.addWidget(save_status)
        controls_layout.addStretch()
        controls_layout.addWidget(save_button)

        layout.addLayout(controls_layout)

        saved_notes = notes_editor.toPlainText()
        autosave_timer = QTimer(tab)
        autosave_timer.setSingleShot(True)
        autosave_timer.setInterval(3000)

        drafts = DraftTracker(
            tab, paper, "notes", {"notes": notes_editor}
        )

        def has_unsaved_changes():
            return notes_editor.toPlainText() != saved_notes

        tab.has_unsaved_changes = has_unsaved_changes

        def update_save_status():
            if has_unsaved_changes():
                save_status.setText("Unsaved changes")
                save_button.setEnabled(True)
                autosave_timer.start()
            else:
                save_status.setText("Saved")
                save_button.setEnabled(False)
                autosave_timer.stop()

        def save_notes():
            nonlocal saved_notes

            autosave_timer.stop()

            if not has_unsaved_changes():
                return

            drafts.flush()
            save_status.setText("Saving...")


            updated_paper = paper.copy()
            updated_paper["notes"] = notes_editor.toPlainText()

            try:
                papers = load_papers()

                if row >= len(papers) or papers[row] != paper:
                    save_status.setText("Save failed")

                    QMessageBox.warning(
                        tab,
                        "Library Changed",
                        "This paper has changed since it was opened. "
                        "Your notes have not been saved."
                    )
                    return

                papers[row] = updated_paper
                save_papers(papers)

            except (OSError, ValueError) as error:
                save_status.setText("Save failed")

                QMessageBox.critical(
                    tab,
                    "Unable to Save Notes",
                    f"Your notes could not be saved.\n\n{error}"
                )
                return

            paper.update(updated_paper)
            saved_notes = notes_editor.toPlainText()
            drafts.reset()

            update_save_status()

        def reload_notes():
            nonlocal saved_notes

            saved_notes = paper.get("notes") or ""
            notes_editor.setPlainText(saved_notes)
            drafts.reset()
            update_save_status()

        tab.reload_notes = reload_notes

        notes_editor.textChanged.connect(update_save_status)
        save_button.clicked.connect(save_notes)

        def autosave_notes():
            if isinstance(QApplication.activeModalWidget(), QMessageBox):
                autosave_timer.start()
                return

            save_notes()

        autosave_timer.timeout.connect(autosave_notes)

        return tab

    def open_paper_details(
        self,
        display_row,
        column,
        open_pdf=False,
        open_journal=False
    ):
        row = self.paper_order[display_row]
        paper = self.papers[row]

        dialog = FocusDialog(self)
        dialog.setWindowTitle("Paper Details")
        available_screen = self.screen().availableGeometry()

        initial_width = min(
            1200,
            int(available_screen.width() * 0.95)
        )

        initial_height = min(
            750,
            int(available_screen.height() * 0.90)
        )

        dialog.resize(initial_width, initial_height)
        theme = get_theme(self.theme_selector.currentData())

        dialog.setStyleSheet(
            get_research_stylesheet(theme)
            + get_notebook_typography(
                self.notebook_scale
            )
        )

        layout = QVBoxLayout(dialog)

        title_label = QLabel(paper.get("title", "Untitled"))
        title_label.setWordWrap(True)

        title_label.setStyleSheet("""
            font-size: 20px;
            font-weight: bold;
        """)

        layout.addWidget(title_label)
        author_label = QLabel(
            paper.get("author") or "Unknown Author"
        )
        author_label.setWordWrap(True)

        status_dropdown = self.create_status_dropdown(
            paper,
            row,
            refresh_table=False
        )

        edit_paper_button = QPushButton("Edit Paper")
        edit_paper_button.setMinimumHeight(34)

        delete_paper_button = QPushButton(
            "Move to Recycle Bin"
        )
        delete_paper_button.setMinimumHeight(34)
        delete_paper_button.setAutoDefault(False)

        delete_paper_button.setObjectName("deletePaperButton")

        header_layout = QHBoxLayout()
        header_layout.addWidget(author_label, 1)
        header_layout.addWidget(status_dropdown)
        header_layout.addWidget(edit_paper_button)
        header_layout.addWidget(delete_paper_button)

        layout.addLayout(header_layout)

        tabs = QTabWidget()

        overview_tab = self.create_overview_tab(paper)
        notes_tab = self.create_notes_tab(paper, row)
        discovery_tab = self.create_response_tab(
            paper, row, DISCOVERY_QUESTIONS
        )
        journal_tab = self.create_journal_tab(paper, row)
        review_tab = self.create_response_tab(
            paper, row, REVIEW_QUESTIONS, numbered=True
        )
        pdf_text_tab = self.create_pdf_text_tab(paper, row)
        pdf_reader_tab = self.create_pdf_reader_tab(paper)

        tabs.setUsesScrollButtons(True)
        tabs.setMovable(False)

        tabs.addTab(overview_tab, "Overview")
        tabs.addTab(discovery_tab, "Discovery")
        tabs.addTab(notes_tab, "Notes")
        tabs.addTab(journal_tab, "Reading Journal")
        tabs.addTab(review_tab, "Final Review")
        tabs.addTab(pdf_text_tab, "PDF Text")

        reading_splitter = QSplitter(
            Qt.Orientation.Horizontal
        )

        reading_splitter.setObjectName("readingSplitter")
        reading_splitter.setChildrenCollapsible(False)
        reading_splitter.setHandleWidth(6)

        reading_splitter.addWidget(pdf_reader_tab)
        reading_splitter.addWidget(tabs)

        reading_splitter.setStretchFactor(0, 55)
        reading_splitter.setStretchFactor(1, 45)

        settings = QSettings("MG Design", "Noetic Margins")

        pdf_toggle_button = QPushButton("Show PDF")
        pdf_toggle_button.setMinimumHeight(34)
        pdf_toggle_button.setAutoDefault(False)
        pdf_toggle_button.setAccessibleName("Show PDF")

        header_layout.insertWidget(
            2,
            pdf_toggle_button
        )

        def save_splitter_position():
            if dialog.restoring_layout:
                return

            if dialog.focus_active:
                if dialog.focus_mode == "research":
                    settings.setValue(
                        "focus/research_splitter",
                        reading_splitter.saveState()
                    )
                return

            if not pdf_reader_tab.isHidden():
                settings.setValue(
                    "reading/splitter",
                    reading_splitter.saveState()
                )

        def restore_splitter_position():
            saved_state = settings.value(
                "reading/splitter"
            )

            if saved_state is not None:
                restored = reading_splitter.restoreState(
                    saved_state
                )

                if restored:
                    return

            reading_splitter.setSizes([660, 540])

        def update_pdf_visibility(show_pdf):
            viewer = pdf_reader_tab.findChild(PdfViewer)
            pdf_available = viewer is not None

            pdf_toggle_button.setEnabled(pdf_available)

            if not pdf_available:
                pdf_reader_tab.hide()

                pdf_toggle_button.setText("PDF Unavailable")

                pdf_toggle_button.setAccessibleName(
                    "PDF Unavailable"
                )

                pdf_toggle_button.setToolTip(
                    "No readable PDF is attached to this paper."
                )

                return

            pdf_toggle_button.setToolTip("")

            if show_pdf:
                pdf_reader_tab.show()

                pdf_toggle_button.setText("Hide PDF")

                pdf_toggle_button.setAccessibleName(
                    "Hide PDF"
                )

                restore_splitter_position()

            else:
                pdf_reader_tab.hide()

                pdf_toggle_button.setText("Show PDF")

                pdf_toggle_button.setAccessibleName(
                    "Show PDF"
                )

        def toggle_pdf():
            show_pdf = pdf_reader_tab.isHidden()
            update_pdf_visibility(show_pdf)

        pdf_toggle_button.clicked.connect(toggle_pdf)

        reading_splitter.splitterMoved.connect(
            save_splitter_position
        )

        def has_unsaved_changes():
            return (
                discovery_tab.has_unsaved_changes()
                or review_tab.has_unsaved_changes()
                or notes_tab.has_unsaved_changes()
            )

        dialog.has_unsaved_changes = has_unsaved_changes

        default_tabs = {
            "to read": discovery_tab,
            "reading": journal_tab,
            "read": review_tab
        }

        status = paper.get("status", "")
        default_tab = default_tabs.get(status, overview_tab)

        if open_pdf:
            tabs.setCurrentWidget(notes_tab)
        elif open_journal:
            tabs.setCurrentWidget(journal_tab)
        else:
            tabs.setCurrentWidget(default_tab)

        update_pdf_visibility(open_pdf)

        def edit_paper():
            nonlocal pdf_text_tab, pdf_reader_tab

            if notes_tab.has_unsaved_changes():
                QMessageBox.warning(
                    dialog,
                    "Unsaved Notes",
                    "Please save your personal notes before "
                    "editing the paper information."
                )
                return

            previous_pdf_path = paper.get("pdf_path") or ""
            selected_tab = tabs.currentIndex()

            result = self.open_paper_form(paper, row)

            if result != QDialog.DialogCode.Accepted:
                return

            self.library_table.item(display_row, 0).setText(
                paper.get("title", "")
            )

            self.library_table.item(display_row, 1).setText(
                paper.get("author", "")
            )

            self.library_table.item(display_row, 2).setText(
                str(paper.get("publication_year", ""))
            )

            display_status = format_reading_status(paper)

            self.library_table.item(display_row, 3).setText(display_status)

            title_label.setText(
                paper.get("title") or "Untitled"
            )

            author_label.setText(
                paper.get("author") or "Unknown Author"
            )

            self.sync_status_dropdown(status_dropdown, paper)
            notes_tab.reload_notes()

            old_overview = tabs.widget(0)
            tabs.removeTab(0)

            tabs.insertTab(
                0,
                self.create_overview_tab(paper),
                "Overview"
            )

            old_overview.deleteLater()

            if previous_pdf_path != paper.get("pdf_path", ""):
                pdf_index = tabs.indexOf(pdf_text_tab)
                old_pdf_tab = pdf_text_tab

                tabs.removeTab(pdf_index)

                pdf_text_tab = self.create_pdf_text_tab(
                    paper, row
                )

                tabs.insertTab(
                    pdf_index,
                    pdf_text_tab,
                    "PDF Text"
                )

                was_visible = not pdf_reader_tab.isHidden()

                old_reader_tab = pdf_reader_tab

                pdf_reader_tab = self.create_pdf_reader_tab(paper)

                reading_splitter.replaceWidget(
                    0, pdf_reader_tab
                )

                old_reader_tab.deleteLater()

                update_pdf_visibility(was_visible)
                dialog.refresh_focus_availability()

            tabs.setCurrentIndex(selected_tab)

        edit_paper_button.clicked.connect(edit_paper)

        layout.addWidget(reading_splitter, 1)

        dialog.setup_focus_workspace(
            layout=layout,
            header_layout=header_layout,
            title_label=title_label,
            splitter=reading_splitter,
            tabs=tabs,
            notes_tab=notes_tab,
            paper=paper,
            external_reader=self.open_attached_pdf,
            update_pdf_visibility=update_pdf_visibility
        )
        
        pending_recycle_record = None

        def delete_paper():
            nonlocal pending_recycle_record

            if has_unsaved_changes():
                QMessageBox.warning(
                    dialog,
                    "Unsaved Changes",
                    "Please save or discard your unfinished "
                    "research before moving this paper."
                )
                return

            if not paper.get("paper_id"):
                QMessageBox.warning(
                    dialog,
                    "Permanent ID Required",
                    "This paper needs a permanent ID.\n\n"
                    "Use option M in the command-line "
                    "interface before moving it."
                )
                return

            title = paper.get("title") or "Untitled"

            answer = QMessageBox.warning(
                dialog,
                "Move to Recycle Bin",
                f'Move "{title}" to the Recycle Bin?\n\n'
                "The paper and its research will be preserved "
                "in the Recycle Bin.\n\n"
                "Your original PDF and recovery drafts "
                "will not be deleted.\n\n"
                "A protected library backup will be created.",
                QMessageBox.StandardButton.Yes |
                QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )

            if answer != QMessageBox.StandardButton.Yes:
                return

            try:
                if (
                    pending_recycle_record is None
                    or pending_recycle_record["paper"] != paper
                ):
                    pending_recycle_record = (
                        recycle_bin.create_record(paper)
                    )

                recycle_bin.move_to_recycle_bin(
                    self.papers,
                    pending_recycle_record
                )

            except (
                OSError, ValueError, TypeError, RecursionError
            ) as error:
                QMessageBox.critical(
                    dialog,
                    "Unable to Move Paper",
                    "The paper could not be moved to the "
                    f"Recycle Bin.\n\n{error}"
                )
                return

            self.refresh_library()

            QMessageBox.information(
                dialog,
                "Paper Moved",
                "The paper and its research have been "
                "preserved in the Recycle Bin."
            )

            dialog.accept()

        delete_paper_button.clicked.connect(delete_paper)       

        dialog.exec()

        for page in (notes_tab, discovery_tab, review_tab):
            page.drafts.reset()

        self.display_library()
        self.refresh_dashboard()
        dialog.deleteLater()

    def confirm_duplicate(self, dialog, papers, new_paper):

        duplicate, match_type = find_duplicate_paper(
            papers,
            new_paper
        )

        if duplicate is None:
            return True

        if match_type == "doi":
            reason = "matching DOI"
        else:
            reason = "matching title and publication year"

        answer = QMessageBox.question(
            dialog,
            "Possible Duplicate",
            f"A paper with a {reason} already exists:\n\n"
            f"{duplicate['title']}\n"
            f"{duplicate['author']}\n\n"
            "Do you want to save this paper anyway?",
            QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        return answer == QMessageBox.StandardButton.Yes

    def open_paper_form(self, paper=None, row=None):
        editing = paper is not None
        dialog = ProtectedDialog(self)
        if editing:
            dialog.setWindowTitle("Edit Paper")
        else:
            dialog.setWindowTitle("Add Paper")
        dialog.resize(600, 500)

        theme = get_theme(self.theme_selector.currentData())

        dialog.setStyleSheet(
            get_form_stylesheet(theme)
        )

        form_layout = QFormLayout(dialog)
        form_layout.setContentsMargins(24, 24, 24, 24)
        form_layout.setSpacing(16)

        title_input = QLineEdit()
        author_input = QLineEdit()
        year_input = QSpinBox()
        year_input.setRange(1000, datetime.now().year + 1)
        year_input.setValue(datetime.now().year)     
        doi_input = QLineEdit()
        source_url_input = QLineEdit()
        tags_input = QLineEdit()
        status_input = QComboBox()
        for value, label in STATUS_LABELS.items():
            status_input.addItem(label, value)

        def browse_pdf():
            file_path, _ = QFileDialog.getOpenFileName(
                dialog,
                "Select a PDF File",
                "",
                "PDF Files (*.pdf)"
            )

            if file_path:
                pdf_input.setText(file_path)

        pdf_input = QLineEdit()
        pdf_input.setAccessibleName("PDF file path")
        pdf_input.setPlaceholderText("Select a PDF file (optional)")

        browse_button = QPushButton("Browse...")

        pdf_layout = QHBoxLayout()
        pdf_layout.addWidget(pdf_input, 1)
        pdf_layout.addWidget(browse_button)

        browse_button.clicked.connect(browse_pdf)

        notes_input = QTextEdit()
        notes_input.setPlaceholderText("Enter personal notes (optional)")
        notes_input.setMinimumHeight(100)
        notes_input.setAcceptRichText(False)
        notes_input.setTabChangesFocus(True)

        title_input.setPlaceholderText("Enter paper title")
        author_input.setPlaceholderText("Enter author name")
        doi_input.setPlaceholderText("Optional DOI")
        source_url_input.setPlaceholderText("Optional source URL")
        tags_input.setPlaceholderText("Separate tags with commas")

        if editing:
            title_input.setText(paper.get("title") or "")
            author_input.setText(paper.get("author") or "")

            publication_year = paper.get("publication_year")

            if publication_year is not None:
                year_input.setMinimum(
                    min(year_input.minimum(), publication_year)
                )
                year_input.setMaximum(
                    max(year_input.maximum(), publication_year)
                )
                year_input.setValue(publication_year)

            doi_input.setText(paper.get("doi") or "")
            source_url_input.setText(paper.get("source_url") or "")

            tags = get_paper_tags(paper)
            tags_input.setText(", ".join(tags))

            status = paper.get("status", "")
            status_index = status_input.findData(status)

            if status_index >= 0:
                status_input.setCurrentIndex(status_index)

            elif status:
                status_input.addItem(status, status)
                status_input.setCurrentIndex(
                    status_input.count() - 1
                )

            else:
                status_input.setPlaceholderText("Not specified")
                status_input.setCurrentIndex(-1)

            pdf_input.setText(paper.get("pdf_path") or "")
            notes_input.setPlainText(paper.get("notes") or "")

        form_layout.addRow("Title:", title_input)
        form_layout.addRow("Author:", author_input)
        form_layout.addRow("Publication Year:", year_input)
        form_layout.addRow("DOI:", doi_input)
        form_layout.addRow("Source URL:", source_url_input)
        form_layout.addRow("Tags:", tags_input)
        form_layout.addRow("Reading Status:", status_input)
        form_layout.addRow("PDF File:", pdf_layout)
        form_layout.addRow("Personal Notes:", notes_input)

        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )

        save_button = button_box.button(
            QDialogButtonBox.StandardButton.Save
        )

        if editing:
            save_button.setText("Save Changes")
        else:
            save_button.setText("Save Paper")

        form_layout.addRow(button_box)

        def get_form_values():
            return {
                "title": title_input.text(),
                "author": author_input.text(),
                "publication_year": year_input.text(),
                "doi": doi_input.text(),
                "source_url": source_url_input.text(),
                "tags": tags_input.text(),
                "status": status_input.currentIndex(),
                "pdf_path": pdf_input.text(),
                "notes": notes_input.toPlainText()
            }

        original_values = get_form_values()

        def has_unsaved_changes():
            return get_form_values() != original_values

        dialog.has_unsaved_changes = has_unsaved_changes

        def validate_form():
            if not title_input.text().strip():
                QMessageBox.warning(
                    dialog,
                    "Missing Title",
                    "Please enter a paper title."
                )
                title_input.setFocus()
                return

            if not author_input.text().strip():
                QMessageBox.warning(
                    dialog,
                    "Missing Author",
                    "Please enter the author's name."
                )
                author_input.setFocus()
                return

            tag_text = tags_input.text().strip()
            tags = []

            for tag in tag_text.split(","):
                cleaned_tag = tag.strip()

                if cleaned_tag:
                    tags.append(cleaned_tag)

            if editing:
                new_paper = paper.copy()
            else:
                new_paper = {
                    "date_added": datetime.now().date().isoformat()
                }

            new_paper.update({
                "title": title_input.text().strip(),
                "author": author_input.text().strip(),
                "publication_year": year_input.value(),
                "tags": tags,
                "notes": notes_input.toPlainText(),
                "pdf_path": clean_pdf_path(pdf_input.text()),
                "doi": normalize_doi(doi_input.text()),
                "source_url": source_url_input.text().strip()
            })

            if status_input.currentIndex() >= 0:
                new_paper["status"] = status_input.currentData()

            if editing:
                old_pdf_path = paper.get("pdf_path") or ""

                if old_pdf_path != new_paper["pdf_path"]:
                    new_paper.pop("extracted_text", None)

            try:
                papers = load_papers()

                if editing:
                    if (
                        row is None
                        or row < 0
                        or row >= len(papers)
                        or papers[row] != paper
                    ):
                        QMessageBox.warning(
                            dialog,
                            "Library Changed",
                            "This paper has changed since it was opened. "
                            "Your changes have not been saved."
                        )
                        return

                    other_papers = papers[:row] + papers[row + 1:]

                    if not self.confirm_duplicate(
                        dialog, other_papers, new_paper
                    ):
                        return

                    papers[row] = new_paper

                else:
                    if not self.confirm_duplicate(
                        dialog, papers, new_paper
                    ):
                        return
                    assign_missing_ids([new_paper])
                    papers.append(new_paper)

                save_papers(papers)

            except (OSError, ValueError) as error:
                QMessageBox.critical(
                    dialog,
                    "Unable to Save Paper",
                    f"The paper could not be saved.\n\n{error}"
                )
                return

            if editing:
                paper.update(new_paper)

                if "extracted_text" not in new_paper:
                    paper.pop("extracted_text", None)

                message = "Your changes have been saved."
            else:
                message = "Your paper has been added to the library."

            QMessageBox.information(
                dialog,
                "Paper Saved",
                message
            )

            dialog.accept()

        button_box.accepted.connect(validate_form)
        button_box.rejected.connect(dialog.reject)

        result = dialog.exec()
        dialog.deleteLater()

        if result == QDialog.DialogCode.Accepted:
            if not editing:
                self.refresh_library()

        return result

if __name__ == "__main__":
    app = QApplication(sys.argv)
    keyboard_handler = ButtonKeyboardHandler(app)
    app.installEventFilter(keyboard_handler)

    window = MainWindow()
    window.show()

    sys.exit(app.exec())

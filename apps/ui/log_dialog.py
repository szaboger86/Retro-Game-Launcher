from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from apps.core.logger import LOG_DIR, LOG_FILE, clear_launcher_log


class LogDialog(QDialog):
    """
    A launcher saját naplója (Súgó > Napló megnyitása). A játékok naplói a játék
    Tulajdonságok ablakának Naplók fülén vannak.
    """

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setWindowTitle("A launcher naplója")
        self.resize(900, 600)

        self.path_label = QLabel(f"Naplófájl helye: {LOG_FILE}")
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.path_label.setWordWrap(True)

        self.log_view = QPlainTextEdit(self)
        self.log_view.setReadOnly(True)
        monospace = QFont("monospace")
        monospace.setStyleHint(QFont.StyleHint.Monospace)
        self.log_view.setFont(monospace)

        refresh_button = QPushButton("Frissítés")
        refresh_button.clicked.connect(self._load_log)
        folder_button = QPushButton("Mappa megnyitása")
        folder_button.clicked.connect(self._open_folder)
        clear_button = QPushButton("Napló törlése...")
        clear_button.clicked.connect(self._clear_log)
        close_button = QPushButton("Bezárás")
        close_button.clicked.connect(self.reject)

        buttons = QHBoxLayout()
        buttons.addWidget(refresh_button)
        buttons.addWidget(folder_button)
        buttons.addWidget(clear_button)
        buttons.addStretch(1)
        buttons.addWidget(close_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self.path_label)
        layout.addWidget(self.log_view, 1)
        layout.addLayout(buttons)

        self._load_log()

    def _load_log(self) -> None:
        log_path = Path(LOG_FILE)

        if not log_path.exists():
            self.log_view.setPlainText(f"A naplófájl még nem létezik:\n\n{log_path}")
            return

        try:
            self.log_view.setPlainText(log_path.read_text(encoding="utf-8", errors="replace"))
        except OSError as error:
            self.log_view.setPlainText(
                f"Nem sikerült beolvasni a naplófájlt:\n\n{log_path}\n\nHiba: {error}"
            )
            return

        # A legfrissebb sorok a végén vannak.
        self.log_view.moveCursor(QTextCursor.MoveOperation.End)

    def _open_folder(self) -> None:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(LOG_DIR)))

    def _clear_log(self) -> None:
        answer = QMessageBox.question(
            self,
            "Napló törlése",
            "Törlöd a launcher naplójának teljes tartalmát?\n\n"
            "A játékok naplóit ez nem érinti.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer == QMessageBox.StandardButton.Yes:
            clear_launcher_log()
            self._load_log()

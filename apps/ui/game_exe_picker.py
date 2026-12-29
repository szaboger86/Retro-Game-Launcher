from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from apps.core.wine_game_finder import GameCandidate, drive_c


_SOURCE_LABELS = {
    "lnk": "parancsikon",
    "diff": "új fájl a telepítés után",
}


def _browse_in_prefix(parent: QWidget | None, prefix: Path) -> str | None:
    start_dir = drive_c(prefix)

    file_path, _ = QFileDialog.getOpenFileName(
        parent,
        "Játék indítófájljának kiválasztása",
        str(start_dir if start_dir.is_dir() else Path.home()),
        "Windows programok (*.exe);;Minden fájl (*)",
    )

    return file_path or None


def _windows_path(prefix: Path, path: Path) -> str:
    """A prefixen belüli fájl útvonala úgy, ahogy a játék látja (C:\\...); máskor a teljes útvonal."""

    try:
        relative = Path(path).resolve().relative_to(drive_c(prefix).resolve())
    except (ValueError, OSError):
        return str(path)

    return "C:\\" + str(relative).replace("/", "\\")


class GameExePickerDialog(QDialog):
    """Több jelölt esetén itt választható ki a fő indítófájl."""

    def __init__(
        self,
        candidates: list[GameCandidate],
        prefix: Path,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.setWindowTitle("Melyik a játék indítófájlja?")
        self.setMinimumSize(800, 480)

        self._prefix = prefix
        self._selected: str | None = None

        self.list_widget = QListWidget()

        for candidate in candidates:
            source = _SOURCE_LABELS.get(candidate.source, candidate.source)
            item = QListWidgetItem(f"{candidate.name}  [{source}]\n{_windows_path(prefix, candidate.path)}")
            item.setData(256, str(candidate.path))  # Qt.UserRole
            item.setToolTip(str(candidate.path))
            self.list_widget.addItem(item)

        # A hosszú (prefixen belüli) útvonalak ne vágódjanak le: vízszintes görgetés, és az
        # ablak a leghosszabb sorhoz igazodik (legfeljebb a képernyő 90%-áig).
        self.list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.list_widget.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.list_widget.setSpacing(3)

        self.list_widget.setCurrentRow(0)
        self.list_widget.itemDoubleClicked.connect(lambda _item: self._accept_current())

        browse_button = QPushButton("Tallózás...")
        browse_button.clicked.connect(self._browse)

        cancel_button = QPushButton("Mégse")
        cancel_button.clicked.connect(self.reject)

        ok_button = QPushButton("Kiválasztás")
        ok_button.setDefault(True)
        ok_button.clicked.connect(self._accept_current)

        buttons = QHBoxLayout()
        buttons.addWidget(browse_button)
        buttons.addStretch(1)
        buttons.addWidget(cancel_button)
        buttons.addWidget(ok_button)

        label = QLabel(
            "Több lehetséges indítófájlt találtam. "
            "Válaszd ki a játék fő indítóját:"
        )
        label.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.addWidget(label)
        layout.addWidget(self.list_widget, 1)
        layout.addLayout(buttons)

        self._fit_to_content()

    def _fit_to_content(self) -> None:
        metrics = self.list_widget.fontMetrics()
        widest = 0

        for row in range(self.list_widget.count()):
            for line in self.list_widget.item(row).text().splitlines():
                widest = max(widest, metrics.horizontalAdvance(line))

        rows = self.list_widget.count()
        wanted_width = max(1000, widest + 120)
        wanted_height = max(560, rows * metrics.lineSpacing() * 2 + rows * 8 + 180)

        screen = self.screen() or QApplication.primaryScreen()

        if screen is not None:
            available = screen.availableGeometry()
            wanted_width = min(wanted_width, int(available.width() * 0.9))
            wanted_height = min(wanted_height, int(available.height() * 0.8))

        self.resize(wanted_width, wanted_height)

    def selected_path(self) -> str | None:
        return self._selected

    def _accept_current(self) -> None:
        item = self.list_widget.currentItem()

        if item is None:
            return

        self._selected = item.data(256)
        self.accept()

    def _browse(self) -> None:
        file_path = _browse_in_prefix(self, self._prefix)

        if file_path:
            self._selected = file_path
            self.accept()


def choose_game_exe(
    parent: QWidget | None,
    prefix: Path,
    candidates: list[GameCandidate],
) -> str | None:
    """
    Visszaadja a kiválasztott játék .exe útvonalát, vagy None-t, ha a
    felhasználó mégsem választott.

    - 1 jelölt: nincs kérdés, azt használja.
    - több jelölt: választóablak.
    - nincs jelölt: kézi tallózás a prefix drive_c mappájában.
    """

    if len(candidates) == 1:
        return str(candidates[0].path)

    if candidates:
        dialog = GameExePickerDialog(candidates, prefix, parent)

        if dialog.exec() != QDialog.Accepted:
            return None

        return dialog.selected_path()

    QMessageBox.information(
        parent,
        "Nem találtam indítófájlt",
        "Nem sikerült automatikusan megtalálni a játék indítófájlját.\n\n"
        "A következő ablakban tallózd be kézzel a telepített játék .exe fájlját.",
    )

    return _browse_in_prefix(parent, prefix)

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from apps.core.covers import BUNDLED_DIRS, adopt_image, can_adopt
from apps.core.game_store import APP_DATA_DIR

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".svg", ".ico", ".bmp", ".webp"}
IMAGE_FILTER = "Képek (*.png *.jpg *.jpeg *.svg *.ico *.bmp *.webp);;Minden fájl (*)"

THUMB = 96


def icon_folders() -> list[Path]:
    """Azok a mappák, amelyeket az ikontallózó végignéz (ahol létezik)."""

    folders = [APP_DATA_DIR / "icons", *BUNDLED_DIRS]

    return [folder for folder in folders if folder.is_dir()]


def find_images(folders: list[Path], limit: int = 400) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()

    for folder in folders:
        for path in sorted(folder.rglob("*")):
            if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
                resolved = path.resolve()

                if resolved not in seen:
                    seen.add(resolved)
                    found.append(path)

            if len(found) >= limit:
                return found

    return found


class IconBrowserDialog(QDialog):
    """Ikontallózó: a launcher ikon- és borítómappáiból választhatsz, vagy más fájlt tallózhatsz."""

    def __init__(
        self,
        current_path: str | None = None,
        parent: QWidget | None = None,
        game_name: str = "",
    ) -> None:
        super().__init__(parent)

        # A máshonnan tallózott képet a fejlesztői példány a program cover/<játék neve>/
        # mappájába másolja, így a következő .deb-be is bekerül (apps/core/covers.py).
        self._game_name = game_name

        self.setWindowTitle("Ikontallózó")
        self.resize(640, 460)

        self._selected: str | None = None
        self._removed = False

        folders = icon_folders()
        folder_text = "\n".join(str(folder) for folder in folders) or "(nincs ikonmappa)"

        hint = QLabel(f"Válassz egy képet a gyűjteményből:\n{folder_text}")
        hint.setWordWrap(True)
        hint.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.list_widget = QListWidget()
        self.list_widget.setViewMode(QListView.ViewMode.IconMode)
        self.list_widget.setIconSize(QSize(THUMB, THUMB))
        self.list_widget.setGridSize(QSize(THUMB + 36, THUMB + 38))
        self.list_widget.setResizeMode(QListView.ResizeMode.Adjust)
        self.list_widget.setMovement(QListView.Movement.Static)
        self.list_widget.setWordWrap(True)
        self.list_widget.setUniformItemSizes(True)

        for path in find_images(folders):
            icon = QIcon(str(path))

            if icon.isNull():
                continue

            item = QListWidgetItem(icon, path.stem)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(str(path))
            self.list_widget.addItem(item)

            if current_path and str(path) == current_path:
                self.list_widget.setCurrentItem(item)

        self.list_widget.itemDoubleClicked.connect(lambda _item: self._accept_current())

        browse_button = QPushButton("Tallózás más helyről...")
        browse_button.clicked.connect(self._browse)

        remove_button = QPushButton("Ikon eltávolítása")
        remove_button.clicked.connect(self._remove)

        cancel_button = QPushButton("Mégse")
        cancel_button.clicked.connect(self.reject)

        select_button = QPushButton("Kiválasztás")
        select_button.setDefault(True)
        select_button.clicked.connect(self._accept_current)

        buttons = QHBoxLayout()
        buttons.addWidget(browse_button)
        buttons.addWidget(remove_button)
        buttons.addStretch(1)
        buttons.addWidget(cancel_button)
        buttons.addWidget(select_button)

        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addWidget(self.list_widget, 1)
        layout.addLayout(buttons)

    def selected_path(self) -> str | None:
        """A kiválasztott kép útvonala; üres szöveg, ha az ikont eltávolították."""

        if self._removed:
            return ""

        return self._selected

    def _accept_current(self) -> None:
        item = self.list_widget.currentItem()

        if item is None:
            return

        self._selected = item.data(Qt.ItemDataRole.UserRole)
        self.accept()

    def _browse(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Ikon kiválasztása",
            str(Path.home()),
            IMAGE_FILTER,
        )

        if not file_path:
            return

        if self._game_name and can_adopt():
            try:
                file_path = str(adopt_image(file_path, self._game_name))
            except OSError as error:
                QMessageBox.warning(
                    self, "Ikontallózó",
                    f"A kép nem másolható a program borítómappájába:\n\n{error}\n\n"
                    "Az eredeti helyéről lesz használva.",
                )

        self._selected = file_path
        self.accept()

    def _remove(self) -> None:
        self._removed = True
        self.accept()

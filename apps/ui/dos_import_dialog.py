"""
Retro Game Launcher - DOS-os játékok felvétele egy egész gyűjtőmappából

A gyűjtőmappa (pl. ~/Games/DOS) minden almappája egy játék; a launcher mindegyikben
megkeresi az indítófájlt (apps/core/dos_game_finder.py). A táblázatban a nevek
szerkeszthetők, az indítófájl dupla kattintással cserélhető, a felvenni nem kívánt
játékok kipipálása kivehető. A már felvett játékok nem kerülnek be újra.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from apps.core.app_settings import load_settings, save_settings
from apps.core.dos_game_finder import (
    DOS_EXECUTABLE_SUFFIXES,
    display_name_from_folder,
    dos_game_dirs,
    scan_dos_collection,
)
from apps.core.game_store import load_games, same_identity, set_demo


NAME_COLUMN = 0
EXECUTABLE_COLUMN = 1
STATUS_COLUMN = 2

_FOLDER_ROLE = Qt.ItemDataRole.UserRole
_EXECUTABLE_ROLE = Qt.ItemDataRole.UserRole + 1


def _already_added(folder: Path, executable: Path | None, existing: list[dict]) -> dict | None:
    """A már felvett játék ebből a mappából (azonos indítófájl, vagy a mappán belüli DOSBox-os játék)."""

    for game in existing:
        path = str(game.get("executable_path", "") or "").strip()

        if not path:
            continue

        if executable is not None and path == str(executable):
            return game

        if str(game.get("type", "")).lower() == "dosbox" and Path(path).is_relative_to(folder):
            return game

    return None


class DosImportDialog(QDialog):
    """Egy DOS-gyűjtőmappa összes játékának felvétele egyszerre."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setWindowTitle("DOS-játékok felvétele mappából")
        self.resize(760, 560)

        intro = QLabel(
            "Válaszd ki a DOS-os játékaid gyűjtőmappáját (pl. ~/Games/DOS). Minden almappa "
            "egy játék; a launcher megkeresi bennük az indítófájlt.\n"
            "A nevek átírhatók, az indítófájl dupla kattintással cserélhető."
        )
        intro.setWordWrap(True)

        self.folder_edit = QLineEdit()
        self.folder_edit.setReadOnly(True)

        browse_button = QPushButton("Tallózás…")
        browse_button.clicked.connect(self._browse_folder)

        folder_row = QHBoxLayout()
        folder_row.addWidget(QLabel("Mappa:"))
        folder_row.addWidget(self.folder_edit, 1)
        folder_row.addWidget(browse_button)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Név", "Indítófájl", "Állapot"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(NAME_COLUMN, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(EXECUTABLE_COLUMN, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(STATUS_COLUMN, QHeaderView.ResizeMode.ResizeToContents)
        self.table.cellDoubleClicked.connect(self._on_double_click)
        self.table.itemChanged.connect(lambda _item: self._update_count())

        all_button = QPushButton("Mind kijelölése")
        all_button.clicked.connect(lambda: self._check_all(True))
        none_button = QPushButton("Egyik sem")
        none_button.clicked.connect(lambda: self._check_all(False))

        self.count_label = QLabel()

        check_row = QHBoxLayout()
        check_row.addWidget(all_button)
        check_row.addWidget(none_button)
        check_row.addStretch(1)
        check_row.addWidget(self.count_label)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.add_button = self.buttons.addButton("Hozzáadás", QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addLayout(folder_row)
        layout.addWidget(self.table, 1)
        layout.addLayout(check_row)
        layout.addWidget(self.buttons)

        self._new_games: list[dict] = []

        dirs = dos_game_dirs(load_settings().get("dos_games_dir"))

        if dirs:
            self._load_folder(dirs[0])
        else:
            self._update_count()

    # --- mappa beolvasása ------------------------------------------------

    def _browse_folder(self) -> None:
        start = self.folder_edit.text() or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "A DOS-játékok gyűjtőmappája", start)

        if folder:
            self._load_folder(Path(folder))

    def _load_folder(self, root: Path) -> None:
        self.folder_edit.setText(str(root))

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

        try:
            found = scan_dos_collection(root)
        finally:
            QApplication.restoreOverrideCursor()

        existing = load_games()

        self.table.blockSignals(True)
        self.table.setRowCount(0)

        for folder, executable in found:
            row = self.table.rowCount()
            self.table.insertRow(row)

            name_item = QTableWidgetItem(display_name_from_folder(folder.name))
            name_item.setData(_FOLDER_ROLE, str(folder))
            name_item.setData(_EXECUTABLE_ROLE, str(executable) if executable else "")

            executable_item = QTableWidgetItem()
            executable_item.setFlags(executable_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            status_item = QTableWidgetItem()
            status_item.setFlags(status_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.table.setItem(row, NAME_COLUMN, name_item)
            self.table.setItem(row, EXECUTABLE_COLUMN, executable_item)
            self.table.setItem(row, STATUS_COLUMN, status_item)

            added = _already_added(folder, executable, existing)

            if added is not None:
                # Már a listában: nem választható.
                name_item.setText(str(added.get("name", "")) or name_item.text())
                name_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                status_item.setText("Már a listában")
                self._show_executable(row, Path(str(added.get("executable_path"))))

                for item in (name_item, executable_item, status_item):
                    item.setForeground(self.palette().color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text))
                continue

            name_item.setFlags(name_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            self._show_executable(row, executable)

        self.table.blockSignals(False)
        self._update_count()

    def _show_executable(self, row: int, executable: Path | None) -> None:
        name_item = self.table.item(row, NAME_COLUMN)
        executable_item = self.table.item(row, EXECUTABLE_COLUMN)
        status_item = self.table.item(row, STATUS_COLUMN)
        folder = Path(name_item.data(_FOLDER_ROLE))

        if executable is None:
            executable_item.setText("—")
            executable_item.setToolTip("")

            if status_item.text() != "Már a listában":
                status_item.setText("Nincs indítófájl")
                name_item.setCheckState(Qt.CheckState.Unchecked)
            return

        try:
            shown = executable.relative_to(folder).as_posix()
        except ValueError:
            shown = str(executable)

        executable_item.setText(shown)
        executable_item.setToolTip(f"{executable}\n\nDupla kattintással cserélhető.")

        if status_item.text() != "Már a listában":
            status_item.setText("Új")
            name_item.setCheckState(Qt.CheckState.Checked)

    def _on_double_click(self, row: int, column: int) -> None:
        if column == NAME_COLUMN:
            return  # a név szerkesztése (a táblázat maga intézi)

        name_item = self.table.item(row, NAME_COLUMN)

        if self.table.item(row, STATUS_COLUMN).text() == "Már a listában":
            return

        folder = name_item.data(_FOLDER_ROLE)
        patterns = " ".join(f"*{suffix} *{suffix.upper()}" for suffix in DOS_EXECUTABLE_SUFFIXES)
        path, _ = QFileDialog.getOpenFileName(
            self, "Indítófájl kiválasztása", folder, f"DOS-os programok ({patterns});;Minden fájl (*)"
        )

        if not path:
            return

        self.table.blockSignals(True)
        name_item.setData(_EXECUTABLE_ROLE, path)
        self._show_executable(row, Path(path))
        self.table.blockSignals(False)
        self._update_count()

    def _check_all(self, checked: bool) -> None:
        self.table.blockSignals(True)

        for row in range(self.table.rowCount()):
            item = self.table.item(row, NAME_COLUMN)

            if item.flags() & Qt.ItemFlag.ItemIsUserCheckable and item.data(_EXECUTABLE_ROLE):
                item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)

        self.table.blockSignals(False)
        self._update_count()

    def _checked_rows(self) -> list[int]:
        return [
            row
            for row in range(self.table.rowCount())
            if self.table.item(row, NAME_COLUMN).flags() & Qt.ItemFlag.ItemIsUserCheckable
            and self.table.item(row, NAME_COLUMN).checkState() == Qt.CheckState.Checked
            and self.table.item(row, NAME_COLUMN).data(_EXECUTABLE_ROLE)
        ]

    def _update_count(self) -> None:
        count = len(self._checked_rows())
        total = self.table.rowCount()
        self.count_label.setText(f"{count} kiválasztva / {total} mappa" if total else "Nincs almappa")
        self.add_button.setText(f"Hozzáadás ({count})")
        self.add_button.setEnabled(count > 0)

    # --- felvétel --------------------------------------------------------

    def _accept(self) -> None:
        existing = load_games()
        new_games: list[dict] = []

        for row in self._checked_rows():
            name_item = self.table.item(row, NAME_COLUMN)
            name = name_item.text().strip()

            if not name:
                self.table.setCurrentCell(row, NAME_COLUMN)
                QMessageBox.warning(self, "Hiányzó név", "Minden kiválasztott játéknak adj nevet.")
                return

            game = {
                "name": name,
                "executable_path": name_item.data(_EXECUTABLE_ROLE),
                "icon_path": "",
                "description": "",
                "type": "dosbox",
                "desktop_path": "",
            }
            set_demo(game, False)

            if any(same_identity(game, other) for other in existing + new_games):
                self.table.setCurrentCell(row, NAME_COLUMN)
                QMessageBox.warning(
                    self,
                    "Ismétlődő név",
                    f"Ilyen nevű játék már van a listában vagy a kiválasztottak között:\n\n{name}\n\n"
                    "Írd át a nevét (dupla kattintás a néven), vagy vedd ki a pipát.",
                )
                return

            new_games.append(game)

        # A gyűjtőmappát megjegyzi: az egyenkénti felvétel is itt keres név alapján.
        settings = load_settings()
        settings["dos_games_dir"] = self.folder_edit.text()
        save_settings(settings)

        self._new_games = new_games
        self.accept()

    def new_games(self) -> list[dict]:
        """A felvenni kívánt játékok (az elfogadás után)."""

        return list(self._new_games)

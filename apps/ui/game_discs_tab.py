"""
Retro Game Launcher - a Tulajdonságok ablak „Lemez” füle

A játék lemezei (ISO fájl vagy mappa, pl. egy CD másolata): hozzáadás, eltávolítás,
felcsatolás / leválasztás, és ISO készítése mappából. A logika az
apps/core/iso_mount.py-ban van, itt csak a felület.

A lista a Mentés gombig csak az ablakban él (data() / apply_to()); a felcsatolás
viszont azonnal megtörténik.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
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

from apps.core import iso_mount
from apps.core.logger import get_logger
from apps.core.wine_settings import game_slug, wine_prefix_path


logger = get_logger(__name__)


class _IsoMakerThread(QThread):
    """Az ISO készítése külön szálon fut, hogy az ablak ne fagyjon le."""

    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, folder: str, output: str, parent=None) -> None:
        super().__init__(parent)
        self._folder = folder
        self._output = output

    def run(self) -> None:
        try:
            result = iso_mount.make_iso_from_folder(self._folder, self._output)
        except Exception as error:  # noqa: BLE001 - a felület kapja meg az üzenetet
            self.failed.emit(str(error))
            return

        self.finished_ok.emit(str(result))


class GameDiscsTab(QWidget):
    """`game_provider` a játék pillanatnyi adatait adja (a név a mappanévhez kell)."""

    def __init__(self, game: dict, game_provider: Callable[[], dict], parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._game_provider = game_provider
        self._initial_count = len(iso_mount.game_discs(game))
        self._maker: _IsoMakerThread | None = None

        intro = QLabel(
            "A játék lemezei. Lehet ISO fájl vagy mappa (pl. egy CD másolata): a Wine az "
            "első lemezt R: CD-meghajtóként látja. Több lemezes játéknál a sorrend számít."
        )
        intro.setWordWrap(True)

        self.disc_list = QListWidget()
        self.disc_list.itemSelectionChanged.connect(self._update_buttons)

        self.add_iso_button = QPushButton("ISO hozzáadása...")
        self.add_iso_button.clicked.connect(self._add_iso)
        self.add_folder_button = QPushButton("Mappa hozzáadása...")
        self.add_folder_button.clicked.connect(self._add_folder)
        self.remove_button = QPushButton("Eltávolítás")
        self.remove_button.clicked.connect(self._remove_selected)

        self.mount_button = QPushButton("Felcsatolás")
        self.mount_button.setToolTip("Felcsatolja a kijelölt lemezt, és az R: meghajtót rá irányítja")
        self.mount_button.clicked.connect(self._mount_selected)
        self.unmount_button = QPushButton("Leválasztás")
        self.unmount_button.clicked.connect(self._unmount_selected)
        self.refresh_button = QPushButton("Frissítés")
        self.refresh_button.clicked.connect(self._refresh)

        self.make_iso_button = QPushButton("ISO készítése mappából...")
        self.make_iso_button.setToolTip(
            "A kijelölt mappa-lemezből (vagy egy kiválasztott mappából) ISO fájlt készít"
        )
        self.make_iso_button.clicked.connect(self._make_iso)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)

        edit_row = QHBoxLayout()
        edit_row.addWidget(self.add_iso_button)
        edit_row.addWidget(self.add_folder_button)
        edit_row.addWidget(self.remove_button)
        edit_row.addStretch(1)

        mount_row = QHBoxLayout()
        mount_row.addWidget(self.mount_button)
        mount_row.addWidget(self.unmount_button)
        mount_row.addWidget(self.refresh_button)
        mount_row.addStretch(1)

        make_row = QHBoxLayout()
        make_row.addWidget(self.make_iso_button)
        make_row.addStretch(1)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(self.disc_list, 1)
        layout.addLayout(edit_row)
        layout.addLayout(mount_row)
        layout.addLayout(make_row)
        layout.addWidget(self.status_label)

        for path in iso_mount.game_discs(game):
            self._append_disc(path)

        self._refresh()

    # --- adatok ------------------------------------------------------------

    def apply_to(self, game: dict) -> None:
        """A lemezlistát a játék adataiba írja (iso_path = 1. lemez, iso_paths több lemeznél)."""

        discs = self.discs()

        if not discs:
            game.pop("iso_path", None)
            game.pop("iso_paths", None)
            return

        game["iso_path"] = discs[0]

        if len(discs) > 1:
            game["iso_paths"] = discs
        else:
            game.pop("iso_paths", None)

    # --- megjelenítés ------------------------------------------------------

    def _slug(self) -> str:
        return game_slug(self._game_provider())

    def _mount_point(self, row: int) -> Path:
        return iso_mount.disc_mount_point(self._slug(), row)

    def _state_text(self, row: int, path: str) -> str:
        if not iso_mount.disc_exists(path):
            return "hiányzik"

        if iso_mount.is_folder_disc(path):
            return "mappa, közvetlenül használva"

        return "felcsatolva" if os.path.ismount(self._mount_point(row)) else "nincs felcsatolva"

    def _refresh(self) -> None:
        for row in range(self.disc_list.count()):
            item = self.disc_list.item(row)
            path = self._path_at(row)
            state = self._state_text(row, path)
            item.setToolTip(f"{row + 1}. lemez – {state}")
            item.setText(f"{row + 1}. lemez: {path}   [{state}]")

        self._update_buttons()

    def _selected_row(self) -> int:
        return self.disc_list.currentRow()

    def _path_at(self, row: int) -> str:
        return str(self.disc_list.item(row).data(Qt.ItemDataRole.UserRole))

    def _append_disc(self, path: str) -> None:
        item = QListWidgetItem(path)
        item.setData(Qt.ItemDataRole.UserRole, path)
        self.disc_list.addItem(item)

    def discs(self) -> list[str]:
        return [self._path_at(row) for row in range(self.disc_list.count())]

    def _update_buttons(self) -> None:
        row = self._selected_row()
        has_selection = row >= 0
        path = self._path_at(row) if has_selection else ""
        is_iso = has_selection and iso_mount.disc_exists(path) and not iso_mount.is_folder_disc(path)

        self.remove_button.setEnabled(has_selection)
        self.mount_button.setEnabled(has_selection and iso_mount.disc_exists(path))
        self.unmount_button.setEnabled(bool(is_iso) and os.path.ismount(self._mount_point(row)))
        self.make_iso_button.setEnabled(self._maker is None)

    def _say(self, text: str) -> None:
        self.status_label.setText(text)

    # --- lista szerkesztése ------------------------------------------------

    def _start_dir(self) -> str:
        discs = self.discs()

        if discs:
            parent = Path(discs[0]).expanduser().parent

            if parent.is_dir():
                return str(parent)

        return str(Path.home())

    def _add_path(self, path: str) -> None:
        if not path or path in self.discs():
            return

        self._append_disc(path)
        self._refresh()

    def _add_iso(self) -> None:
        paths, _filter = QFileDialog.getOpenFileNames(
            self, "Lemezkép (ISO) hozzáadása", self._start_dir(), "Lemezképek (*.iso *.img);;Minden fájl (*)"
        )

        for path in paths:
            self._add_path(path)

    def _add_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Lemez mappa hozzáadása", self._start_dir())
        self._add_path(path)

    def _release_all(self) -> None:
        """Lemezlista-változás előtt minden felcsatolt lemez leválik (a csatolási mappák sorszám szerintiek)."""

        for mount_point in iso_mount.all_disc_mount_points(self._slug(), max(self._initial_count, self.disc_list.count())):
            iso_mount.unmount_iso(mount_point)

    def _remove_selected(self) -> None:
        row = self._selected_row()

        if row < 0:
            return

        self._release_all()
        self.disc_list.takeItem(row)
        self._refresh()
        self._say("A lemez kikerült a listából (a Mentés gombbal lesz végleges). A felcsatolt lemezek leváltak.")

    # --- felcsatolás ------------------------------------------------------

    def _mount_selected(self) -> None:
        row = self._selected_row()

        if row < 0:
            return

        path = self._path_at(row)
        game = self._game_provider()
        prefix = wine_prefix_path(game)

        try:
            if (prefix / "system.reg").exists():
                mounted = iso_mount.insert_disc(path, self._slug(), row, prefix)
                self._say(f"{row + 1}. lemez behelyezve: {mounted} (R: meghajtó)")
            else:
                mounted = iso_mount.mount_iso(path, self._mount_point(row))
                self._say(
                    f"{row + 1}. lemez felcsatolva: {mounted}. A Wine-prefix még nincs meg, "
                    "az R: meghajtó a játék indításakor / telepítésekor köt rá."
                )
        except iso_mount.IsoMountError as error:
            QMessageBox.warning(self, "Lemez felcsatolása", str(error))
            return

        self._refresh()

    def _unmount_selected(self) -> None:
        row = self._selected_row()

        if row < 0:
            return

        iso_mount.unmount_iso(self._mount_point(row))

        if os.path.ismount(self._mount_point(row)):
            QMessageBox.warning(
                self,
                "Lemez leválasztása",
                "A lemez nem választható le (valószínűleg még használja egy futó program).",
            )
        else:
            self._say(f"{row + 1}. lemez leválasztva.")

        self._refresh()

    # --- ISO készítése mappából ------------------------------------------

    def _make_iso(self) -> None:
        row = self._selected_row()
        folder = self._path_at(row) if row >= 0 and iso_mount.is_folder_disc(self._path_at(row)) else ""

        if not folder:
            folder = QFileDialog.getExistingDirectory(self, "Mappa kiválasztása ISO-hoz", self._start_dir())

        if not folder:
            return

        if iso_mount.iso_maker_command() is None:
            QMessageBox.information(
                self,
                "ISO készítése",
                "Nincs ISO-készítő program a gépen.\n\nTelepítés:\nsudo apt install genisoimage",
            )
            return

        suggestion = str(Path(folder).expanduser().parent / f"{Path(folder).name}.iso")
        output, _filter = QFileDialog.getSaveFileName(self, "Az ISO mentése", suggestion, "Lemezkép (*.iso)")

        if not output:
            return

        if not output.lower().endswith(".iso"):
            output += ".iso"

        self._maker = _IsoMakerThread(folder, output, self)
        self._maker.finished_ok.connect(lambda path, source=folder: self._iso_ready(path, source))
        self._maker.failed.connect(self._iso_failed)
        self._maker.finished.connect(self._maker_done)
        self.make_iso_button.setEnabled(False)
        self._say("ISO készítése folyamatban...")
        QApplication.setOverrideCursor(Qt.CursorShape.BusyCursor)
        self._maker.start()

    def _maker_done(self) -> None:
        QApplication.restoreOverrideCursor()
        self._maker = None
        self._update_buttons()

    def _iso_failed(self, message: str) -> None:
        self._say("Az ISO készítése nem sikerült.")
        QMessageBox.warning(self, "ISO készítése", message)

    def _iso_ready(self, iso_path: str, source_folder: str) -> None:
        self._say(f"Az ISO elkészült: {iso_path}")

        sources = self.discs()
        replace_row = sources.index(source_folder) if source_folder in sources else -1

        if replace_row >= 0:
            question = "Az ISO elkészült. A mappa-lemezt cseréljem le rá a listában?"
        else:
            question = "Az ISO elkészült. Hozzáadjam a játék lemezeihez?"

        answer = QMessageBox.question(
            self, "ISO készítése", f"{question}\n\n{iso_path}", QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )

        if answer != QMessageBox.Yes:
            return

        if replace_row >= 0:
            self._release_all()
            self.disc_list.item(replace_row).setData(Qt.ItemDataRole.UserRole, iso_path)
        else:
            self._append_disc(iso_path)

        self._refresh()

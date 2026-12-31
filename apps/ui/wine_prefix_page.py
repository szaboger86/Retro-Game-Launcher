"""
Retro Game Launcher - Beállítások / Wine oldal: a meglévő Wine-prefixek

Felsorolja a prefixeket (játék, architektúra, méret), és mindegyiken elérhetők a
szokásos műveletek: winecfg, regedit, winetricks, mappa megnyitása, Wine-folyamatok
leállítása, Windows-verzió átállítása, törlés. A műveletek azonnal végbemennek,
nem a Beállítások ablak OK gombjára.
"""

from __future__ import annotations

from PySide6.QtCore import QThread, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QInputDialog,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from apps.core import wine_prefixes
from apps.core.wine_prefixes import PrefixError, PrefixInfo
from apps.ui.main_window_parts.game_helpers import format_size


COL_NAME, COL_GAME, COL_ARCH, COL_SIZE, COL_NOTES = range(5)

ARCH_LABELS = {"win32": "32 bites", "win64": "64 bites", "?": "—"}


class _SizeWorker(QThread):
    """A prefixek méretét sorban számolja, hogy a lista azonnal megjelenjen."""

    measured = Signal(str, object)

    def __init__(self, infos: list[PrefixInfo], parent=None) -> None:
        super().__init__(parent)
        self._infos = infos
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        for info in self._infos:
            if self._stop:
                return

            self.measured.emit(info.name, wine_prefixes.prefix_size(info.path))


class WinePrefixPage(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._infos: dict[str, PrefixInfo] = {}
        self.games_changed = False  # átnevezés után a főablak játéklistáját újra kell tölteni
        self._worker: _SizeWorker | None = None

        intro = QLabel(
            "A launcher Wine-prefixei (játékonként egy). A műveletek azonnal végbemennek. "
            "A törlés a prefixben lévő telepített játékot és mentéseket is eltávolítja, a játék "
            "bejegyzése megmarad, és következő indításkor a prefix újra létrejön."
        )
        intro.setWordWrap(True)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Prefix", "Játék", "Architektúra", "Méret", "Megjegyzés"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.header().setStretchLastSection(True)
        self.tree.header().setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.itemSelectionChanged.connect(self._update_buttons)

        self.winecfg_button = QPushButton("winecfg")
        self.winecfg_button.clicked.connect(lambda: self._run(wine_prefixes.open_winecfg))
        self.regedit_button = QPushButton("regedit")
        self.regedit_button.clicked.connect(lambda: self._run(wine_prefixes.open_regedit))
        self.winetricks_button = QPushButton("winetricks")
        self.winetricks_button.clicked.connect(lambda: self._run(wine_prefixes.open_winetricks))
        self.folder_button = QPushButton("Mappa megnyitása")
        self.folder_button.clicked.connect(self._open_folder)
        self.kill_button = QPushButton("Folyamatok leállítása")
        self.kill_button.setToolTip("wineserver -k: a prefix összes futó Wine-folyamata leáll")
        self.kill_button.clicked.connect(self._kill)

        self.version_combo = QComboBox()

        for value, label in wine_prefixes.WINDOWS_VERSIONS:
            self.version_combo.addItem(label, value)

        self.version_button = QPushButton("Windows-verzió beállítása")
        self.version_button.setToolTip("winecfg -v: csak a Windows-verziót állítja, a 32/64 bit nem változik")
        self.version_button.clicked.connect(self._set_version)

        self.rename_button = QPushButton("Átnevezés...")
        self.rename_button.setToolTip(
            "A prefix mappájának átnevezése; a játék bejegyzése (indítófájl) vele együtt frissül"
        )
        self.rename_button.clicked.connect(self._rename)

        self.delete_button = QPushButton("Törlés...")
        self.delete_button.clicked.connect(self._delete)

        self.refresh_button = QPushButton("Frissítés")
        self.refresh_button.clicked.connect(self.reload)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)

        tools_row = QHBoxLayout()

        for button in (self.winecfg_button, self.regedit_button, self.winetricks_button, self.folder_button):
            tools_row.addWidget(button)

        tools_row.addStretch(1)

        version_row = QHBoxLayout()
        version_row.addWidget(QLabel("Windows-verzió:"))
        version_row.addWidget(self.version_combo)
        version_row.addWidget(self.version_button)
        version_row.addStretch(1)

        danger_row = QHBoxLayout()
        danger_row.addWidget(self.kill_button)
        danger_row.addWidget(self.rename_button)
        danger_row.addWidget(self.delete_button)
        danger_row.addStretch(1)
        danger_row.addWidget(self.refresh_button)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(self.tree, 1)
        layout.addLayout(tools_row)
        layout.addLayout(version_row)
        layout.addLayout(danger_row)
        layout.addWidget(self.status_label)

        self.reload()

    # --- lista -------------------------------------------------------------

    def reload(self) -> None:
        selected = self._selected_name()
        self._stop_worker()

        infos = wine_prefixes.list_prefixes()
        self._infos = {info.name: info for info in infos}
        self.tree.clear()

        for info in infos:
            item = QTreeWidgetItem(
                [
                    info.name,
                    info.game_name,
                    ARCH_LABELS.get(info.arch, info.arch),
                    "...",
                    ", ".join(info.notes),
                ]
            )
            item.setData(COL_NAME, Qt.ItemDataRole.UserRole, info.name)
            item.setToolTip(COL_NAME, str(info.path))
            self.tree.addTopLevelItem(item)

            if info.name == selected:
                self.tree.setCurrentItem(item)

        if not infos:
            self.status_label.setText("Még nincs Wine-prefix: az első Windows-os játék telepítésekor jön létre.")
        else:
            self.status_label.setText(f"{len(infos)} prefix")

        self._worker = _SizeWorker(infos, self)
        self._worker.measured.connect(self._show_size)
        self._worker.start()
        self._update_buttons()

    def _show_size(self, name: str, size: int) -> None:
        if name in self._infos:
            self._infos[name].size_bytes = int(size)

        for row in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(row)

            if item.data(COL_NAME, Qt.ItemDataRole.UserRole) == name:
                item.setText(COL_SIZE, format_size(int(size)))
                break

    def _stop_worker(self) -> None:
        if self._worker is not None:
            self._worker.stop()
            self._worker.wait(5000)
            self._worker = None

    def shutdown(self) -> None:
        """Az ablak bezárásakor leállítja a méretszámoló szálat."""

        self._stop_worker()

    # --- kijelölés ---------------------------------------------------------

    def _selected_name(self) -> str | None:
        item = self.tree.currentItem()
        return item.data(COL_NAME, Qt.ItemDataRole.UserRole) if item is not None else None

    def _selected(self) -> PrefixInfo | None:
        name = self._selected_name()
        return self._infos.get(name) if name else None

    def _update_buttons(self) -> None:
        info = self._selected()
        has = info is not None
        initialized = has and info.initialized

        for button in (self.winecfg_button, self.regedit_button, self.winetricks_button,
                       self.version_button, self.kill_button):
            button.setEnabled(bool(initialized))

        self.version_combo.setEnabled(bool(initialized))
        self.folder_button.setEnabled(has)
        self.rename_button.setEnabled(has and info.game is not None)
        self.delete_button.setEnabled(has)

    # --- műveletek ---------------------------------------------------------

    def _run(self, action) -> None:
        info = self._selected()

        if info is None:
            return

        try:
            action(info)
        except PrefixError as error:
            QMessageBox.warning(self, "Wine-prefix", str(error))

    def _open_folder(self) -> None:
        info = self._selected()

        if info is not None and not QDesktopServices.openUrl(QUrl.fromLocalFile(str(info.path))):
            QMessageBox.warning(self, "Wine-prefix", f"A mappa nem nyitható meg:\n\n{info.path}")

    def _kill(self) -> None:
        self._run(wine_prefixes.kill_processes)
        self.status_label.setText("A prefix Wine-folyamatai leállítva.")

    def _set_version(self) -> None:
        info = self._selected()

        if info is None:
            return

        value = self.version_combo.currentData()

        try:
            wine_prefixes.set_windows_version(info, value)
        except PrefixError as error:
            QMessageBox.warning(self, "Wine-prefix", str(error))
            return

        self.status_label.setText(f"{info.name}: Windows-verzió beállítva ({self.version_combo.currentText()}).")

    def _rename(self) -> None:
        info = self._selected()

        if info is None:
            return

        new_name, accepted = QInputDialog.getText(
            self, "Wine-prefix átnevezése", "Az új mappanév:", text=info.name
        )

        if not accepted or not new_name.strip():
            return

        try:
            name = wine_prefixes.rename_prefix(info, new_name)
        except PrefixError as error:
            QMessageBox.warning(self, "Wine-prefix átnevezése", str(error))
            return

        self.games_changed = True
        self.reload()
        self.status_label.setText(f"{info.name} átnevezve: {name}")

    def _delete(self) -> None:
        info = self._selected()

        if info is None:
            return

        size = format_size(info.size_bytes) if info.size_bytes is not None else "ismeretlen méretű"
        game_text = (
            f"A(z) {info.game_name} játék bejegyzése megmarad, de a telepített fájljai és mentései "
            "a prefixben vannak, azok is elvesznek."
            if info.game
            else "Ehhez a prefixhez nem tartozik játék a listában."
        )

        answer = QMessageBox.warning(
            self,
            "Wine-prefix törlése",
            f"Törlöd a(z) {info.name} prefixet ({size})?\n\n{info.path}\n\n{game_text}\n\n"
            "Ez nem vonható vissza.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            wine_prefixes.delete_prefix(info)
        except PrefixError as error:
            QMessageBox.warning(self, "Wine-prefix törlése", str(error))
            return

        self.reload()
        self.status_label.setText(f"{info.name} törölve.")

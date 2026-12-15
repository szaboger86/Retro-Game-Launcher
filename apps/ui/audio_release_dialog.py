"""
Retro Game Launcher - „Hangkimenet felszabadítása” ablak (Eszközök menü)

Kiírja, mely programok használják a hangkártya-kimeneteket (pl. a HDMI-n lévő
Soundbart), és a kijelölteket bezárja. Játék előtt és után is hasznos: a játék után
futva maradt FluidSynth miatt például az mpv néma marad, egy nyitva felejtett
mpv miatt pedig a játék. A felderítés és a bezárás: apps/core/audio_busy.py.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from apps.core import audio_busy

_HOLDER_ROLE = Qt.ItemDataRole.UserRole


class AudioReleaseDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Hangkimenet felszabadítása")
        self.resize(640, 380)

        intro = QLabel(
            "Ezek a programok használják most a hangkártya kimeneteit (pl. a Soundbart). "
            "Amíg valamelyik nyitva tartja, egy közvetlenül hozzá kapcsolódó program "
            "(pl. az mpv filmnézéskor, vagy egy játék) hang nélkül maradhat.\n"
            "Jelöld ki, amit bezárnál – a hangrendszer alapfolyamatai nem zárhatók be."
        )
        intro.setWordWrap(True)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Program", "PID", "Kimenet", "Megjegyzés"])
        self.tree.setRootIsDecorated(False)
        self.tree.itemChanged.connect(self._update_buttons)

        self.result_label = QLabel()
        self.result_label.setWordWrap(True)

        refresh = QPushButton("Frissítés")
        refresh.clicked.connect(self.refresh)
        self.close_button = QPushButton("Kijelöltek bezárása")
        self.close_button.clicked.connect(self._close_selected)

        row = QHBoxLayout()
        row.addWidget(refresh)
        row.addStretch()
        row.addWidget(self.close_button)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(self.tree, 1)
        layout.addWidget(self.result_label)
        layout.addLayout(row)
        layout.addWidget(buttons)

        self.refresh()

    def refresh(self) -> None:
        self.tree.blockSignals(True)
        self.tree.clear()
        holders = audio_busy.find_output_holders()

        if holders is None:
            self.result_label.setText("A foglaltság nem ellenőrizhető (a pw-dump nem futott le).")
            holders = []
        elif not holders:
            self.result_label.setText("✔ Egyik hangkimenetet sem használja most semmi.")
        elif self.result_label.text().startswith("✔ Egyik"):
            self.result_label.clear()

        for holder in holders:
            notes = []

            if holder["direct"]:
                notes.append("közvetlenül (ALSA)")
            if holder["unit"] and not holder["unit"].startswith("app-"):
                notes.append(f"szolgáltatás: {holder['unit']}")
            if holder["protected"]:
                notes.append("rendszerfolyamat – nem zárható be")
            elif holder["suggested"]:
                notes.append("a MIDI-zenéhez kell, játék után fölösleges")

            item = QTreeWidgetItem([
                holder["name"],
                str(holder["pid"] or "–"),
                ", ".join(holder["outputs"]),
                "; ".join(notes),
            ])
            item.setData(0, _HOLDER_ROLE, holder)

            if holder["protected"]:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable & ~Qt.ItemFlag.ItemIsEnabled)
            else:
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(0, Qt.CheckState.Checked if holder["suggested"] else Qt.CheckState.Unchecked)

            self.tree.addTopLevelItem(item)

        for column in range(4):
            self.tree.resizeColumnToContents(column)

        self.tree.blockSignals(False)
        self._update_buttons()

    def _checked(self) -> list[dict]:
        holders = []

        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)

            if item.flags() & Qt.ItemFlag.ItemIsUserCheckable and item.checkState(0) == Qt.CheckState.Checked:
                holders.append(item.data(0, _HOLDER_ROLE))

        return holders

    def _update_buttons(self, *_args) -> None:
        self.close_button.setEnabled(bool(self._checked()))

    def _close_selected(self) -> None:
        messages = [audio_busy.close_holder(holder)[1] for holder in self._checked()]
        self.result_label.setText("\n".join(messages))
        self.refresh()


def show_audio_release(parent) -> None:
    AudioReleaseDialog(parent).exec()

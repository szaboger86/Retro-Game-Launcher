"""A hang nélkül futó FluidSynth javítása (a Beállítások és az első indítás varázslója használja)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from apps.core import midi_service
from apps.core.logger import get_logger


logger = get_logger(__name__)

SILENT_TEXT = (
    "A FluidSynth fut, de nincs hangkimenete, ezért a MIDI-zene nem szól. "
    "Ez a Debian FluidSynth-szolgáltatásának alapbeállításával fordul elő PipeWire mellett."
)


def repair_with_dialog(parent: QWidget | None) -> bool:
    """Rákérdez, megjavítja, és kiírja az eredményt. Igaz, ha utána szól."""

    if midi_service.service_active():
        detail = (
            f"A rendszer FluidSynth-szolgáltatásához felhasználói beállítást írok "
            f"({midi_service.USER_CONFIG}; a meglévőt .bak néven megőrzöm): PipeWire/PulseAudio "
            "hangkimenet, és hogy a hangszerver után induljon. Utána újraindítom a szolgáltatást."
        )
    else:
        detail = "Leállítom a FluidSynth-et, és hangkimenettel újraindítom."

    answer = QMessageBox.question(parent, "MIDI-hang javítása", f"{SILENT_TEXT}\n\n{detail}\n\nJavítsam?")

    if answer != QMessageBox.StandardButton.Yes:
        return False

    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

    try:
        message = midi_service.repair()
    except (RuntimeError, OSError) as error:
        QApplication.restoreOverrideCursor()
        logger.warning("A FluidSynth javítása nem sikerült: %s", error)
        QMessageBox.warning(parent, "MIDI-hang javítása", str(error))
        return False

    QApplication.restoreOverrideCursor()
    QMessageBox.information(parent, "MIDI-hang javítása", message)
    return True

# apps/ui/main_window_parts/statusbar.py
# --------------------------------------
# állapotsor frissítése



# Térkép a main_window -hoz:

# apps/
# └── ui/
#    ├── main_window.py              # marad a MainWindow osztály központja
#    └── main_window/
#        ├── __init__.py
#        ├── menus.py                # Fájl / Súgó menük
#        ├── toolbar.py              # eszköztár, Új játék gomb
#    *   ├── statusbar.py            # állapotsor frissítése
#        ├── game_list.py            # lista feltöltése, kijelölés, lista UI
#        └── game_actions.py         # hozzáadás, szerkesztés, törlés, indítás





from html import escape
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWidgets import QLabel

from apps.core import midi_service
from apps.core.game_store import APP_DATA_DIR


def data_dir_display(path: Path = APP_DATA_DIR) -> str:
    """Az adatmappa rövid alakja (a saját mappa ~-ként)."""

    try:
        return "~/" + str(Path(path).relative_to(Path.home()))
    except ValueError:
        return str(path)


def setup_status_bar(window):
    """
    Állapotsor létrehozása.
    """

    window.status_games_count_label = QLabel("0 játék")
    window.status_total_size_label = QLabel("Méret összesen: 0 B")
    window.status_selected_size_label = QLabel("Kijelölve: -")

    # Melyik adatmappát (játéklista, prefixek, naplók) használja ez a példány: a stabil és a
    # preview csomag, illetve a fejlesztői példány mind külön mappát használ. Kattintásra
    # megnyílik a fájlkezelőben.
    url = QUrl.fromLocalFile(str(APP_DATA_DIR)).toString()
    window.status_data_dir_label = QLabel(
        f'Adatok: <a href="{escape(url)}">{escape(data_dir_display())}</a>'
    )
    window.status_data_dir_label.setOpenExternalLinks(True)
    window.status_data_dir_label.setToolTip(
        f"Ez a példány ezt az adatmappát használja (játéklista, Wine-prefixek, naplók):\n"
        f"{APP_DATA_DIR}\n\nKattints a megnyitásához."
    )

    # A MIDI-szintetizátor (FluidSynth) állapota és a bejelentkezéskori indulása. A játék
    # indulása / kilépése a launcheren kívül változtatja, ezért időzítő frissíti.
    window.status_midi_label = QLabel()

    status_bar = window.statusBar()
    status_bar.addWidget(window.status_games_count_label)
    status_bar.addWidget(window.status_data_dir_label)
    status_bar.addPermanentWidget(window.status_midi_label)
    status_bar.addPermanentWidget(window.status_total_size_label)
    status_bar.addPermanentWidget(window.status_selected_size_label)

    window.status_midi_timer = QTimer(window)
    window.status_midi_timer.setInterval(MIDI_REFRESH_MS)
    window.status_midi_timer.timeout.connect(lambda: update_midi_status(window))
    window.status_midi_timer.start()
    update_midi_status(window)


MIDI_REFRESH_MS = 5000


def midi_status_texts() -> tuple[str, str] | None:
    """Az állapotsor MIDI-felirata és súgója; None, ha a FluidSynth nincs telepítve."""

    if not midi_service.is_installed():
        return None

    if not midi_service.is_running():
        state, detail = "leállítva", "A FluidSynth nem fut."
    elif midi_service.service_active():
        state, detail = "fut (szolgáltatás)", "A rendszer FluidSynth-szolgáltatása fut (fluidsynth.service)."
    else:
        state, detail = "fut", "A launcher saját FluidSynth-példánya fut."

    autostart = midi_service.autostart_enabled()
    login = "be" if autostart else "ki"
    login_detail = (
        "Bejelentkezéskor a szolgáltatás magától elindul."
        if autostart
        else "Bejelentkezéskor a szolgáltatás nem indul el."
    )

    return (
        f"MIDI: {state} · bejelentkezéskor: {login}",
        f"{detail}\n{login_detail}\n\nBeállítások > Hang > MIDI",
    )


def update_midi_status(window) -> None:
    texts = midi_status_texts()
    label = window.status_midi_label
    label.setVisible(texts is not None)

    if texts is not None:
        label.setText(texts[0])
        label.setToolTip(texts[1])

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

from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QLabel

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

    status_bar = window.statusBar()
    status_bar.addWidget(window.status_games_count_label)
    status_bar.addWidget(window.status_data_dir_label)
    status_bar.addPermanentWidget(window.status_total_size_label)
    status_bar.addPermanentWidget(window.status_selected_size_label)

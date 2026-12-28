"""
Retro Game Launcher - az alkalmazás saját beállításai (nem a játékoké)

Egyszerű JSON fájl az app-adat könyvtárban. Sérült vagy hiányzó fájl esetén
az alapértékekkel dolgozik, hogy a launcher mindig elinduljon.
"""

import json

from apps.core.game_store import APP_DATA_DIR
from apps.core.logger import get_logger


logger = get_logger(__name__)

SETTINGS_FILE = APP_DATA_DIR / "settings.json"

VIEW_GRID = "grid"   # miniatúrás (rács) nézet
VIEW_LIST = "list"   # lista (táblázat) nézet

THEMES = ("dark", "light")

DEFAULT_SETTINGS = {
    "view_mode": VIEW_GRID,
    "theme": "dark",
    # Ragyogó, kiemelkedő kijelölés mindkét nézetben; kikapcsolva egyszerű színes keret.
    "glow_selection": True,
    "first_run_done": False,  # az első indítási varázsló már lefutott-e
    # Az első lépések varázslóban választott játéktípus: "dos" vagy "windows_dos" (None: még nem választott).
    "game_support": None,
    # A launcher naplójának törlése: "manual" (csak kézzel), "weekly" vagy "monthly".
    "log_cleanup": "manual",
    "log_cleared_at": None,  # az utolsó törlés ideje (ISO), ettől számít az időköz
    # Hibakeresés mód: a részletes (DEBUG) sorok is a naplóba kerülnek.
    "log_debug": False,
    # A kikapcsolt funkciók naplója (apps/core/logger.py LOG_AREAS kulcsai); a hibák így is naplózódnak.
    "log_areas_off": [],
    # A MIDI (FluidSynth) hangereje, a -g kapcsoló értéke (apps/core/midi_service.py).
    "midi_gain": 1.0,
    # A MIDI hangkészlete (SoundFont .sf2/.sf3); üres: a rendszer alapértelmezettje.
    "midi_soundfont": "",
    # A MIDI csak játék közben fusson: indításkor elindul, a játék kilépésekor leáll. Így a
    # hangkimenetet (pl. HDMI-Soundbar) nem foglalja tovább, és az mpv megnyithatja (2026-12-06).
    "midi_only_while_playing": True,
    # A listanézet rendezése: oszlop (0 = Név, 1 = Típus) és irány; alapból Név szerint ABC.
    "list_sort_column": 0,
    "list_sort_descending": False,
    # A DOS-os játékok gyűjtőmappája (pl. ~/Games/DOS); üres: a szokásos helyeken keres.
    # Új DOS-os játék felvételekor itt keresi a név alapján a játék mappáját.
    "dos_games_dir": "",
    # Miniatűr nézet csoportosítása: "none", "type" (típus szerint) vagy "letter" (kezdőbetű).
    "grid_group_by": "none",
    # Az összecsukott csoportok csoportosítási módonként: {"type": ["Wine"], "letter": ["D"]}.
    "grid_collapsed_groups": {},
}


def load_settings() -> dict:
    settings = dict(DEFAULT_SETTINGS)

    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return settings

    if isinstance(data, dict):
        settings.update(data)

    if settings.get("view_mode") not in (VIEW_GRID, VIEW_LIST):
        settings["view_mode"] = DEFAULT_SETTINGS["view_mode"]

    if settings.get("log_cleanup") not in ("manual", "weekly", "monthly"):
        settings["log_cleanup"] = DEFAULT_SETTINGS["log_cleanup"]

    if settings.get("list_sort_column") not in (0, 1):
        settings["list_sort_column"] = DEFAULT_SETTINGS["list_sort_column"]

    if settings.get("grid_group_by") not in ("none", "type", "letter"):
        settings["grid_group_by"] = DEFAULT_SETTINGS["grid_group_by"]

    if not isinstance(settings.get("grid_collapsed_groups"), dict):
        settings["grid_collapsed_groups"] = {}

    if not isinstance(settings.get("list_sort_descending"), bool):
        settings["list_sort_descending"] = DEFAULT_SETTINGS["list_sort_descending"]

    if not isinstance(settings.get("glow_selection"), bool):
        settings["glow_selection"] = DEFAULT_SETTINGS["glow_selection"]

    if settings.get("theme") not in THEMES:
        settings["theme"] = DEFAULT_SETTINGS["theme"]

    return settings


def save_settings(settings: dict) -> None:
    try:
        APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(
            json.dumps(settings, ensure_ascii=False, indent=4), encoding="utf-8"
        )
    except OSError as error:
        logger.warning("A beállítások mentése nem sikerült: %s", error)

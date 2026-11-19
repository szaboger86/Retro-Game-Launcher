"""
Az eddig sikeresen kipróbált (működő) játékok, rendszer szerinti kategóriákban.

A kategória megmondja, milyen rendszeren futott a játék (DOS / Windows-verzió, 32 vagy
64 bit), így új játék felvételekor nem kell találgatni. A beállítások a valóban működő
játékbejegyzésekből és a docs/ mappa tapasztalati leírásaiból valók.

Ha egy játéknak van saját profilja (wine_profiles.py), a felvételkor a profil
automatikusan beállítja az itt leírtakat.

A lista szerkeszthető (Súgó > Támogatott játékok): az adatmappa supported_games.json
fájljába mentődik (a telepített és a fejlesztői példány saját listát kap). Amíg a fájl
nem létezik, a lenti gyári lista érvényes; a gyári lista visszaállítása törli a fájlt.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field

from apps.core.game_store import APP_DATA_DIR
from apps.core.logger import get_logger


logger = get_logger(__name__)

SUPPORTED_GAMES_FILE = APP_DATA_DIR / "supported_games.json"

RUNNERS = ("Wine", "DOSBox")


@dataclass
class SupportedGame:
    name: str
    year: str
    runner: str                      # "Wine" vagy "DOSBox"
    profile: str | None              # a wine_profiles.py profilazonosítója, ha van
    settings: list[tuple[str, str]]  # (beállítás, érték) párok a megjelenítéshez
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "year": self.year,
            "runner": self.runner,
            "profile": self.profile,
            "settings": [[key, value] for key, value in self.settings],
            "notes": list(self.notes),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SupportedGame":
        settings = []

        for pair in data.get("settings") or []:
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                settings.append((str(pair[0]), str(pair[1])))

        return cls(
            name=str(data.get("name") or "").strip() or "Névtelen játék",
            year=str(data.get("year") or "").strip(),
            runner=data.get("runner") if data.get("runner") in RUNNERS else RUNNERS[0],
            profile=str(data["profile"]) if data.get("profile") else None,
            settings=settings,
            notes=[str(note) for note in data.get("notes") or [] if str(note).strip()],
        )


@dataclass
class SupportedCategory:
    title: str
    description: str
    games: list[SupportedGame]

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "description": self.description,
            "games": [game.to_dict() for game in self.games],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SupportedCategory":
        return cls(
            title=str(data.get("title") or "").strip() or "Névtelen kategória",
            description=str(data.get("description") or "").strip(),
            games=[
                SupportedGame.from_dict(game)
                for game in data.get("games") or []
                if isinstance(game, dict)
            ],
        )


def load_categories() -> list[SupportedCategory]:
    """A szerkesztett lista, vagy ha még nincs (vagy hibás), a gyári lista másolata."""

    try:
        data = json.loads(SUPPORTED_GAMES_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return copy.deepcopy(DEFAULT_CATEGORIES)
    except (OSError, json.JSONDecodeError) as error:
        logger.warning("A támogatott játékok listája nem olvasható (%s), gyári lista", error)
        return copy.deepcopy(DEFAULT_CATEGORIES)

    if not isinstance(data, list):
        return copy.deepcopy(DEFAULT_CATEGORIES)

    return [SupportedCategory.from_dict(item) for item in data if isinstance(item, dict)]


def save_categories(categories: list[SupportedCategory]) -> None:
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    SUPPORTED_GAMES_FILE.write_text(
        json.dumps([category.to_dict() for category in categories], ensure_ascii=False, indent=4),
        encoding="utf-8",
    )


def reset_to_defaults() -> list[SupportedCategory]:
    """Törli a szerkesztett listát; utána újra a gyári lista érvényes."""

    try:
        SUPPORTED_GAMES_FILE.unlink()
    except FileNotFoundError:
        pass

    return copy.deepcopy(DEFAULT_CATEGORIES)


DEFAULT_CATEGORIES: list[SupportedCategory] = [
    SupportedCategory(
        title="DOS (DOSBox)",
        description="MS-DOS-os játékok. Nem kell hozzájuk Wine, a DOSBox futtatja őket.",
        games=[
            SupportedGame(
                name="Shadow Warrior (teljes és demó)",
                year="1997",
                runner="DOSBox",
                profile=None,
                settings=[
                    ("Típus", "DOSBox"),
                    ("Futtatható fájl", "SW.EXE"),
                    ("DOSBox-beállítások", "alapértelmezett"),
                ],
                notes=[
                    "A teljes és a demó változat külön játékként is felvehető.",
                ],
            ),
        ],
    ),
    SupportedCategory(
        title="Windows 95 – 32 bit (Wine)",
        description=(
            "1995–1998 körüli, DirectDraw-os játékok. Kis, rögzített felbontásban "
            "rajzolnak, ezért Waylandon skálázó (cnc-ddraw vagy gamescope) kell a "
            "teljes képernyőhöz."
        ),
        games=[
            SupportedGame(
                name="Command & Conquer: Red Alert",
                year="1996",
                runner="Wine",
                profile="red-alert",
                settings=[
                    ("Windows-verzió", "Windows 95"),
                    ("Architektúra", "32 bit"),
                    ("Felbontás", "640x400 (a játék saját felbontása)"),
                    ("Teljes képernyő", "igen"),
                    ("Skálázás", "cnc-ddraw (telepítéskor letölti)"),
                    ("Esync/Fsync", "kikapcsolva"),
                    ("Telepítő", "SETUP95/SETUP.EXE (az autorun-menü kimarad)"),
                    ("Futtatható fájl", "RA95.EXE"),
                ],
                notes=[
                    "A cnc-ddraw a játék 640x400-as képét a teljes képernyőre nagyítja "
                    "(képarány megtartva), a beállított felbontástól függetlenül.",
                    "A cnc-ddraw fájljai (ddraw.dll, ddraw.ini) az első indításkor a játék "
                    "mappájába kerülnek; a ddraw.ini-ben finomhangolható.",
                ],
            ),
        ],
    ),
    SupportedCategory(
        title="Windows 10 – 64 bit, közösségi javítócsomaggal (Wine)",
        description=(
            "Régi DirectDraw-os játékok, amelyekhez közösségi csomag hozza a cnc-ddraw-t "
            "és a CD-zenét fájlból. A skálázást a cnc-ddraw végzi, gamescope nem kell."
        ),
        games=[
            SupportedGame(
                name="Worms 2 (+ Worms2 Plus 1.7.1)",
                year="1997",
                runner="Wine",
                profile="worms2",
                settings=[
                    ("Windows-verzió", "Windows 10"),
                    ("Architektúra", "64 bit (alapértelmezett prefix)"),
                    ("Teljes képernyő", "igen (cnc-ddraw)"),
                    ("Gamescope (skálázás)", "nem"),
                    ("DLL-felülírás", "ddraw, winmm, dsound, wsock32 = natív"),
                    ("Wine Mono", "igen (magától települ)"),
                    ("Kiegészítő", "Worms2 Plus (felajánlja, ha az ISO mellett van)"),
                    ("Futtatható fájl", "frontend.exe"),
                ],
                notes=[
                    "Telepítéskor elég az ISO-t kiválasztani: a launcher a Flash-menüt "
                    "megkerüli, utána felajánlja a Worms2 Plus telepítését.",
                    "Meccs közben az üres sáv alul a kifelé zoomolt nézet (egérgörgő), "
                    "nem megjelenítési hiba.",
                    "Részletek: docs/WORMS2_WINE_TAPASZTALATOK.md",
                ],
            ),
        ],
    ),
    SupportedCategory(
        title="Windows 10 – 32 bit, játék-CD (Wine)",
        description="Lemezképről (ISO) futó, 32 bites játékok.",
        games=[
            SupportedGame(
                name="DCCD002 (játék-CD)",
                year="",
                runner="Wine",
                profile="dccd002",
                settings=[
                    ("Windows-verzió", "Windows 10"),
                    ("Architektúra", "32 bit"),
                    ("Felbontás", "800x600"),
                    ("Teljes képernyő", "igen"),
                    ("Gamescope (skálázás)", "igen"),
                    ("Winetricks", "d3dx9 (24–43), directplay, dinput, dinput8, vcrun6"),
                    ("Futtatható fájl", "DCCD002.exe (a lemezről)"),
                ],
                notes=[
                    "Windows 95 módban nincs MIDI-zene, ezért marad a Windows 10.",
                ],
            ),
        ],
    ),
    SupportedCategory(
        title="Windows XP – 64 bit (Wine)",
        description=(
            "2007 körüli, DirectX 9/10-es játékok. Windows XP módban a DirectX 9-es "
            "megjelenítővel futnak, DXVK-val."
        ),
        games=[
            SupportedGame(
                name="Crysis",
                year="2007",
                runner="Wine",
                profile="crysis",
                settings=[
                    ("Windows-verzió", "Windows XP 64 bit"),
                    ("Architektúra", "64 bit"),
                    ("Wine", "10.8-staging (a rendszer Wine-jával nem megy)"),
                    ("Felbontás", "a kijelző natív felbontása"),
                    ("Teljes képernyő", "igen"),
                    ("Gamescope (skálázás)", "nem"),
                    ("Esync/Fsync", "kikapcsolva (a telepítőnél is)"),
                    ("Winetricks", "vcrun2005, vcrun2013, dxvk"),
                    ("Futtatható fájl", "Bin64/Crysis.exe"),
                ],
                notes=[
                    "Waylandon csak natív felbontáson van jó helyen az egér.",
                    "Részletek: docs/CRYSIS_WINE_TAPASZTALATOK.md",
                ],
            ),
        ],
    ),
]

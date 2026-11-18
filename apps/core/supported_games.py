"""
Az eddig sikeresen kipróbált (működő) játékok, rendszer szerinti kategóriákban.

A kategória megmondja, milyen rendszeren futott a játék (DOS / Windows-verzió, 32 vagy
64 bit), így új játék felvételekor nem kell találgatni. A beállítások a valóban működő
játékbejegyzésekből és a docs/ mappa tapasztalati leírásaiból valók.

Ha egy játéknak van saját profilja (wine_profiles.py), a felvételkor a profil
automatikusan beállítja az itt leírtakat.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SupportedGame:
    name: str
    year: str
    runner: str                      # "Wine" vagy "DOSBox"
    profile: str | None              # a wine_profiles.py profilazonosítója, ha van
    settings: list[tuple[str, str]]  # (beállítás, érték) párok a megjelenítéshez
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SupportedCategory:
    title: str
    description: str
    games: list[SupportedGame]


SUPPORTED_CATEGORIES: list[SupportedCategory] = [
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
            "rajzolnak, ezért Waylandon gamescope kell a teljes képernyőhöz."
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
                    ("Gamescope (skálázás)", "igen"),
                    ("Esync/Fsync", "kikapcsolva"),
                    ("Futtatható fájl", "RA95.EXE"),
                ],
                notes=[
                    "A játék 640x400-ban rajzol (nem 640x480-ban); ha a gamescope más "
                    "felbontást kap, a kép a bal felső sarokba kerül.",
                    "Ha a gamescope ablaka nem tölti ki a képernyőt, a Super+F "
                    "teljes képernyőre vált (a KDE megjegyzi).",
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

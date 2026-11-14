"""
Retro Game Launcher - kiadási csatorna (stabil / előzetes / fejlesztői)

A stabil (retro-game-launcher) és az előzetes (retro-game-launcher-preview) csomag
külön csomagnév, külön programmappa, külön parancs, külön menübejegyzés és külön
adatmappa alatt fut, ezért egymás mellé telepíthető, nem írják felül egymást.

A CHANNEL értékét a packaging/deb/build_deb.sh írja át a csomagba kerülő másolatban
("stable" vagy "preview"); a repóban mindig "dev" marad, így ág- és merge-független.
"""

CHANNEL = "dev"

CHANNEL_STABLE = "stable"
CHANNEL_PREVIEW = "preview"
CHANNEL_DEV = "dev"

CHANNEL_LABELS = {
    CHANNEL_STABLE: "Stabil verzió",
    CHANNEL_PREVIEW: "Előzetes verzió (preview)",
    CHANNEL_DEV: "Fejlesztői verzió",
}

BASE_PACKAGE_NAME = "retro-game-launcher"
BASE_APP_ID = "io.github.szabogergely26.RetroGameLauncher"
BASE_DISPLAY_NAME = "Retro Game Launcher"


def package_name(channel: str) -> str:
    """A csomag, a parancs, a programmappa és az adatmappa neve."""

    return BASE_PACKAGE_NAME + ("-preview" if channel == CHANNEL_PREVIEW else "")


def app_id(channel: str) -> str:
    """RDNS azonosító: a .desktop fájl, az ikon és a metainfo neve."""

    return BASE_APP_ID + (".Preview" if channel == CHANNEL_PREVIEW else "")


def display_name(channel: str) -> str:
    return BASE_DISPLAY_NAME + (" Preview" if channel == CHANNEL_PREVIEW else "")


# A forráskódból futtatott (dev) példány a stabil nevekkel azonosítja magát
# (pl. a Wayland-es ablakikonhoz), az adatait a game_store választja ki.
_IDENTITY = CHANNEL_PREVIEW if CHANNEL == CHANNEL_PREVIEW else CHANNEL_STABLE

PACKAGE_NAME = package_name(_IDENTITY)
APP_ID = app_id(_IDENTITY)
APP_DISPLAY_NAME = display_name(_IDENTITY)
CHANNEL_LABEL = CHANNEL_LABELS.get(CHANNEL, CHANNEL)

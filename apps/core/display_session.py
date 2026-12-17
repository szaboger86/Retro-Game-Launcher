"""
Retro Game Launcher - a grafikus munkamenet (Wayland / X11) szerinti döntések

X11-en a Wine maga tud felbontást váltani, így a régi, kis felbontású játékok
gamescope nélkül is teljes képernyősek (a DCCD002 menüje és demói X11-en így jók,
2026-11-20). Waylanden az XWayland nem vált felbontást: ott a gamescope kell.
A profil "gamescope" kulcsa ezért lehet "wayland" is: csak Wayland-munkamenetben.
"""

from __future__ import annotations

import os

GAMESCOPE_WAYLAND_ONLY = "wayland"


def is_wayland() -> bool:
    return (
        os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
        or bool(os.environ.get("WAYLAND_DISPLAY"))
    )


def gamescope_enabled(settings: dict) -> bool:
    """Kell-e gamescope ennél a játéknál, ebben a munkamenetben."""

    value = settings.get("gamescope")

    if value == GAMESCOPE_WAYLAND_ONLY:
        return is_wayland()

    return bool(value)

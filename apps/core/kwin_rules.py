"""
Retro Game Launcher - KDE (KWin) ablakszabály a teljes képernyőhöz

KDE Waylanden a KWin figyelmen kívül hagyja, ha egy XWayland-ablak (Wine) vagy a
gamescope ablaka már a megnyitáskor teljes képernyőt kér: a játék kis ablakban
indul, és csak Alt+Enter / Super+F után kerül teljes képernyőre (2026-11-19,
Red Alert cnc-ddraw-val, DCCD002 gamescope-pal). Egy ablakszabály
("teljes képernyő: kényszerítés") a KWin oldaláról teszi teljes képernyőre.

A szabály a felhasználó ~/.config/kwinrulesrc fájljába kerül (a KDE
Rendszerbeállítások > Ablakkezelés > Ablakszabályok alatt látható, törölhető);
a launcher csak a saját szabályait kezeli, a Description-ben lévő jelölő alapján.
A profil "kwin_fullscreen": True kulcsa kéri; a launcher létrehozás előtt rákérdez.
"""

from __future__ import annotations

import configparser
import os
import shutil
import subprocess
import uuid
from pathlib import Path

from apps.core.logger import get_logger


logger = get_logger(__name__)

RULES_FILE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "kwinrulesrc"
MARKER = "Retro Game Launcher"

# KWin szabálytípusok: 2 = kényszerítés; ablakosztály-egyezés: 1 = pontos.
_RULE_FORCE = "2"
_MATCH_EXACT = "1"


class KWinRuleError(Exception):
    pass


def available() -> bool:
    """Igaz, ha KDE fut, és a szabály beírható (kwriteconfig6)."""

    from apps.core.display_session import is_wayland

    # Csak Waylanden kell: X11-en a Wine maga kezeli a teljes képernyőt, és a szabály
    # a kis indítóablakokat (pl. DCCD002) is teljes képernyőre kényszerítené.
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    return "KDE" in desktop and is_wayland() and shutil.which("kwriteconfig6") is not None


def window_class(settings: dict, executable_path: str) -> str:
    """Az indított játék ablakosztálya: gamescope-nál "gamescope", Wine-nál az .exe kisbetűs neve."""

    from apps.core.display_session import gamescope_enabled

    if gamescope_enabled(settings):
        return "gamescope"

    return Path(executable_path).name.lower()


def _read() -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str

    try:
        parser.read(RULES_FILE, encoding="utf-8")
    except (OSError, configparser.Error) as error:
        logger.debug("A kwinrulesrc nem olvasható: %s", error)

    return parser


def _add_rule(entries: tuple[tuple[str, str], ...]) -> None:
    parser = _read()
    rules = [item.strip() for item in parser.get("General", "rules", fallback="").split(",") if item.strip()]
    group = str(uuid.uuid4())

    for key, value in entries:
        _write(group, key, value)

    rules.append(group)
    _write("General", "rules", ",".join(rules))
    _write("General", "count", str(len(rules)))
    _reconfigure()


def has_rule(wm_class: str) -> bool:
    parser = _read()
    active = parser.get("General", "rules", fallback="").split(",")

    for group in active:
        group = group.strip()

        if (
            group
            and parser.has_section(group)
            and parser.get(group, "wmclass", fallback="") == wm_class
            and parser.get(group, "fullscreenrule", fallback="") == _RULE_FORCE
        ):
            return True

    return False


def _write(group: str, key: str, value: str) -> None:
    result = subprocess.run(
        ["kwriteconfig6", "--file", str(RULES_FILE), "--group", group, "--key", key, value],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )

    if result.returncode != 0:
        raise KWinRuleError(f"A KWin-szabály írása nem sikerült: {result.stderr.strip()}")


def _reconfigure() -> None:
    commands = [
        ["qdbus6", "org.kde.KWin", "/KWin", "reconfigure"],
        ["dbus-send", "--session", "--type=method_call", "--dest=org.kde.KWin",
         "/KWin", "org.kde.KWin.reconfigure"],
    ]

    for command in commands:
        if shutil.which(command[0]) is None:
            continue

        try:
            if subprocess.run(command, capture_output=True, timeout=15, check=False).returncode == 0:
                return
        except (OSError, subprocess.TimeoutExpired):
            continue

    logger.warning("A KWin nem töltötte újra a szabályokat; a következő bejelentkezéskor él.")


# A launcher Wine virtuális asztalának ablaka (lásd wine_settings.build_wine_command).
DESKTOP_CLASS = "explorer.exe"
DESKTOP_TITLE = "retro-game-launcher - Wine Desktop"


def frame_available() -> bool:
    """A keret-szabály X11-en is értelmes, ezért itt a munkamenet típusa nem számít."""

    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    return "KDE" in desktop and shutil.which("kwriteconfig6") is not None


def has_frame_rule() -> bool:
    parser = _read()
    active = parser.get("General", "rules", fallback="").split(",")

    return any(
        parser.has_section(group.strip())
        and parser.get(group.strip(), "title", fallback="") == DESKTOP_TITLE
        and parser.get(group.strip(), "noborderrule", fallback="") == _RULE_FORCE
        for group in active
        if group.strip()
    )


def add_frame_rule() -> None:
    """
    Új szabály: a launcher virtuális asztalának mindig legyen ablakkerete. Egyes játékoknál
    (pl. NFS Most Wanted, X11) a KWin keret nélkül nyitja meg, és nem lehet mozgatni.
    """

    if not frame_available():
        raise KWinRuleError("A KWin-szabály csak KDE alatt hozható létre (kwriteconfig6 kell).")

    if has_frame_rule():
        return

    _add_rule((
        ("Description", f"{MARKER}: ablakkeret a Wine virtuális asztalnak"),
        ("wmclass", DESKTOP_CLASS),
        ("wmclassmatch", _MATCH_EXACT),
        ("wmclasscomplete", "false"),
        ("title", DESKTOP_TITLE),
        ("titlematch", _MATCH_EXACT),
        ("noborder", "false"),
        ("noborderrule", _RULE_FORCE),
    ))
    logger.info("KWin-szabály létrehozva: ablakkeret a virtuális asztalnak")


def add_fullscreen_rule(wm_class: str, game_name: str) -> None:
    """Új szabály: a wm_class ablakosztályú ablak mindig teljes képernyős."""

    if not available():
        raise KWinRuleError("A KWin-szabály csak KDE alatt hozható létre (kwriteconfig6 kell).")

    if has_rule(wm_class):
        return

    _add_rule((
        ("Description", f"{MARKER}: {game_name} teljes képernyő ({wm_class})"),
        ("wmclass", wm_class),
        ("wmclassmatch", _MATCH_EXACT),
        ("wmclasscomplete", "false"),
        ("fullscreen", "true"),
        ("fullscreenrule", _RULE_FORCE),
    ))
    logger.info("KWin-szabály létrehozva: %s teljes képernyő (%s)", wm_class, group)

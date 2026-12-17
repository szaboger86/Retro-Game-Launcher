"""
Retro Game Launcher - a program által használt külső programok ellenőrzése

Az első indítási varázsló ezt használja: megmutatja, mi hiányzik, és Debian alapú
rendszeren (apt-get + pkexec) felajánlja a telepítést. Rendszercsomagot soha nem
telepítünk magától, csak a felhasználó megerősítésével.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

REQUIRED = "required"
RECOMMENDED = "recommended"
OPTIONAL = "optional"

KIND_LABELS = {REQUIRED: "szükséges", RECOMMENDED: "ajánlott", OPTIONAL: "nem kötelező"}

# Melyik játéktípushoz kell a program. Az első lépések varázslóban választott mód szerint
# csak a szükségeseket mutatjuk és telepítjük.
GROUP_DOS = "dos"
GROUP_WINDOWS = "windows"

MODE_DOS = "dos"                  # csak DOS-os játékok: DOSBox
MODE_WINDOWS_DOS = "windows_dos"  # Windows- és DOS-os játékok: a teljes Wine + DOSBox
MODES = (MODE_DOS, MODE_WINDOWS_DOS)

MODE_GROUPS = {
    MODE_DOS: (GROUP_DOS,),
    MODE_WINDOWS_DOS: (GROUP_DOS, GROUP_WINDOWS),
}

# Debianon a játékok (pl. gamescope) gyakran a /usr/games alatt vannak, ami nincs a PATH-ban.
EXTRA_PATHS = ("/usr/games", "/usr/local/games")


@dataclass(frozen=True)
class Dependency:
    key: str
    label: str
    binary: str
    package: str
    kind: str
    purpose: str
    group: str = GROUP_WINDOWS
    # A fő csomag mellé telepítendő további csomagok (pl. a FluidSynth hangkészlete).
    extra_packages: tuple[str, ...] = ()
    # Ha meg van adva, ez dönti el, hogy megvan-e (pl. nem futtatható fájl, hanem csomag).
    checker: Callable[[], str | None] | None = None


# A 32 bites Windows-programokhoz (régi játékok, telepítők, a winetricks regedit-hívásai)
# a Wine 32 bites része kell. Debianon ez a wine32:i386 csomag, ami az i386 architektúra
# engedélyezése nélkül nem telepíthető. Nélküle a wineboot ezzel áll le:
# "/lib/ld-linux.so.2: could not open" vagy "it looks like wine32 is missing".
WINE32_PACKAGE = "wine32:i386"
I386_LOADER = Path("/lib/ld-linux.so.2")


def _dpkg_installed(package: str) -> bool:
    if shutil.which("dpkg-query") is None:
        return False

    try:
        result = subprocess.run(
            ["dpkg-query", "-W", "-f=${Status}", package],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return False

    # pl. "install ok installed"; a "not-installed" (törölt csomag maradványa) nem számít.
    return result.returncode == 0 and result.stdout.split()[-1:] == ["installed"]


SOUNDFONT = Path("/usr/share/sounds/sf2/FluidR3_GM.sf2")


def fluidsynth_support() -> str | None:
    """A FluidSynth csak a General MIDI hangkészlettel együtt ad hangot."""

    binary = find_binary("fluidsynth")
    return binary if binary and SOUNDFONT.is_file() else None


def i386_enabled() -> bool:
    """Igaz, ha a dpkg-ben engedélyezve van az i386 (32 bites) architektúra."""

    if shutil.which("dpkg") is None:
        return False

    try:
        result = subprocess.run(
            ["dpkg", "--print-foreign-architectures"], capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.SubprocessError):
        return False

    return "i386" in result.stdout.split()


WINE64_PACKAGE = "wine64"
WINE64_LOADERS = (Path("/usr/lib/wine/wine64"), Path("/usr/bin/wine64"))


def wine64_support() -> str | None:
    """
    A Wine 64 bites része. Debianon a "wine" csomag a wine64 VAGY a wine32 csomagot
    húzza be: ha a wine32:i386 már fent van, a wine64 kimarad, és 64 bites prefix
    (pl. "WINEARCH set to win64 but ... is a 32-bit installation") nem hozható létre.
    """

    if shutil.which("dpkg-query") is not None:
        return WINE64_PACKAGE if _dpkg_installed(WINE64_PACKAGE) else None

    for loader in WINE64_LOADERS:
        if loader.is_file():
            return str(loader)

    return None


def wine32_support() -> str | None:
    """A 32 bites Wine-támogatás helye, ha megvan (egyébként None)."""

    if shutil.which("dpkg-query") is not None:
        return WINE32_PACKAGE if _dpkg_installed(WINE32_PACKAGE) and I386_LOADER.exists() else None

    # Nem Debian alapú rendszeren legalább a 32 bites programbetöltőnek meg kell lennie.
    return str(I386_LOADER) if I386_LOADER.exists() else None


# A Wine a játékok videóit (pl. a GTA San Andreas MPEG-1 intróit) a GStreamerrel játssza le,
# 32 bites prefixben a 32 bites (i386) bővítményekkel. Ha ezek hiányoznak, a naplóban
# "Missing decoder: MPEG-1 System Stream" áll, a videó helyén fekete kép van, és egyes
# játékok (GTA SA) ilyenkor időnként már indításkor összeomlanak.
GSTREAMER32_PACKAGES = (
    "gstreamer1.0-libav:i386",
    "gstreamer1.0-plugins-bad:i386",
    "gstreamer1.0-plugins-ugly:i386",
)
GSTREAMER32_PLUGIN_DIRS = (
    Path("/usr/lib/i386-linux-gnu/gstreamer-1.0"),
    Path("/usr/lib32/gstreamer-1.0"),
)


def gstreamer32_support() -> str | None:
    """A 32 bites GStreamer videódekóderei (libav, bad, ugly), ha mind megvannak."""

    if shutil.which("dpkg-query") is not None:
        if all(_dpkg_installed(package) for package in GSTREAMER32_PACKAGES):
            return GSTREAMER32_PACKAGES[0]

        return None

    # Nem Debian alapú rendszeren a libav-bővítmény meglétét nézzük.
    for directory in GSTREAMER32_PLUGIN_DIRS:
        plugin = directory / "libgstlibav.so"

        if plugin.is_file():
            return str(plugin)

    return None


DEPENDENCIES: tuple[Dependency, ...] = (
    Dependency("dosbox", "DOSBox", "dosbox", "dosbox", REQUIRED, "DOS-os játékok futtatása", GROUP_DOS),
    Dependency(
        "wine", "Wine", "wine", "wine", RECOMMENDED,
        "Windows-os játékok (egyes profilok saját Wine-verziót használnak)",
    ),
    Dependency(
        "wine64", "Wine 64 bites része", "", WINE64_PACKAGE, RECOMMENDED,
        "64 bites Windows-játékok (pl. Crysis) és 64 bites Wine-prefixek",
        checker=wine64_support,
    ),
    Dependency(
        "wine32", "Wine 32 bites része", "", WINE32_PACKAGE, RECOMMENDED,
        "32 bites Windows-játékok és telepítők (a letöltött Wine-verzióknak is kell)",
        checker=wine32_support,
    ),
    Dependency(
        "gstreamer32", "GStreamer 32 bites videódekóderek", "", GSTREAMER32_PACKAGES[0], RECOMMENDED,
        "Videók (intrók, átvezetők) a 32 bites Windows-játékokban; nélkülük pl. a "
        "GTA San Andreas indításkor összeomolhat",
        checker=gstreamer32_support, extra_packages=GSTREAMER32_PACKAGES[1:],
    ),
    Dependency(
        "winetricks", "Winetricks", "winetricks", "winetricks", RECOMMENDED,
        "Windows-komponensek (Visual C++, DXVK stb.) a Wine-prefixekhez",
    ),
    Dependency("fuseiso", "fuseiso", "fuseiso", "fuseiso", RECOMMENDED, "ISO lemezképek felcsatolása root nélkül"),
    Dependency(
        "fuse-overlayfs", "fuse-overlayfs", "fuse-overlayfs", "fuse-overlayfs", RECOMMENDED,
        "Írható lemez a lemezről futó játékokhoz (a CD-re író régi játékok miatt)",
    ),
    Dependency(
        "gamescope", "gamescope", "gamescope", "gamescope", OPTIONAL,
        "Kis felbontású játékok skálázása Waylanden",
    ),
    Dependency(
        "fluidsynth", "FluidSynth", "fluidsynth", "fluidsynth", OPTIONAL,
        "MIDI-hang a DOS-os játékokhoz (a hangkészlettel együtt)", GROUP_DOS,
        checker=fluidsynth_support, extra_packages=("fluid-soundfont-gm",),
    ),
    Dependency(
        "alsa-utils", "ALSA MIDI-eszközök", "aseqsend", "alsa-utils", OPTIONAL,
        "A játék után beragadt MIDI-hangok elengedése (aseqsend)", GROUP_DOS,
    ),
)


def find_binary(name: str) -> str | None:
    found = shutil.which(name)

    if found:
        return found

    for directory in EXTRA_PATHS:
        candidate = Path(directory) / name

        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)

    return None


def _locate(dependency: Dependency) -> str | None:
    if dependency.checker is not None:
        return dependency.checker()

    return find_binary(dependency.binary)


def dependencies_for(mode: str | None = None) -> tuple[Dependency, ...]:
    """A választott módhoz tartozó függőségek (mód nélkül mind)."""

    if mode is None:
        return DEPENDENCIES

    groups = MODE_GROUPS.get(mode, MODE_GROUPS[MODE_WINDOWS_DOS])
    return tuple(dependency for dependency in DEPENDENCIES if dependency.group in groups)


def check(mode: str | None = None) -> list[tuple[Dependency, str | None]]:
    """(függőség, megtalált útvonal vagy None) párok."""

    return [(dependency, _locate(dependency)) for dependency in dependencies_for(mode)]


def missing_packages(
    kinds: tuple[str, ...] = (REQUIRED, RECOMMENDED), mode: str | None = None
) -> list[str]:
    packages: list[str] = []

    for dep, path in check(mode):
        if path is None and dep.kind in kinds:
            packages.extend((dep.package, *dep.extra_packages))

    return packages


def can_install_with_apt() -> bool:
    return shutil.which("apt-get") is not None and shutil.which("pkexec") is not None


def _needs_i386(packages: list[str]) -> bool:
    return any(package.endswith(":i386") for package in packages) and not i386_enabled()


def install_command(packages: list[str]) -> list[str]:
    if _needs_i386(packages):
        # Az i386 csomagokhoz előbb engedélyezni kell az architektúrát és frissíteni a listát;
        # egyetlen pkexec-hívás, hogy csak egyszer kérjen jelszót.
        script = (
            "dpkg --add-architecture i386 && apt-get update && apt-get install -y "
            + " ".join(shlex.quote(package) for package in packages)
        )
        return ["pkexec", "sh", "-c", script]

    return ["pkexec", "apt-get", "install", "-y", *packages]


def manual_command(packages: list[str]) -> str:
    install = "sudo apt install " + " ".join(packages)

    if _needs_i386(packages):
        return "sudo dpkg --add-architecture i386 && sudo apt update && " + install

    return install

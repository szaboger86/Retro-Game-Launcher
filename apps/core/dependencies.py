"""
Retro Game Launcher - a program által használt külső programok ellenőrzése

Az első indítási varázsló ezt használja: megmutatja, mi hiányzik, és Debian alapú
rendszeren (apt-get + pkexec) felajánlja a telepítést. Rendszercsomagot soha nem
telepítünk magától, csak a felhasználó megerősítésével.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

REQUIRED = "required"
RECOMMENDED = "recommended"
OPTIONAL = "optional"

KIND_LABELS = {REQUIRED: "szükséges", RECOMMENDED: "ajánlott", OPTIONAL: "nem kötelező"}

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


DEPENDENCIES: tuple[Dependency, ...] = (
    Dependency("dosbox", "DOSBox", "dosbox", "dosbox", REQUIRED, "DOS-os játékok futtatása"),
    Dependency(
        "wine", "Wine", "wine", "wine", RECOMMENDED,
        "Windows-os játékok (egyes profilok saját Wine-verziót használnak)",
    ),
    Dependency(
        "winetricks", "Winetricks", "winetricks", "winetricks", RECOMMENDED,
        "Windows-komponensek (Visual C++, DXVK stb.) a Wine-prefixekhez",
    ),
    Dependency("fuseiso", "fuseiso", "fuseiso", "fuseiso", RECOMMENDED, "ISO lemezképek felcsatolása root nélkül"),
    Dependency(
        "gamescope", "gamescope", "gamescope", "gamescope", OPTIONAL,
        "Kis felbontású játékok skálázása Waylanden",
    ),
    Dependency("fluidsynth", "FluidSynth", "fluidsynth", "fluidsynth", OPTIONAL, "MIDI-hang a DOS-os játékokhoz"),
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


def check() -> list[tuple[Dependency, str | None]]:
    """(függőség, megtalált útvonal vagy None) párok."""

    return [(dependency, find_binary(dependency.binary)) for dependency in DEPENDENCIES]


def missing_packages(kinds: tuple[str, ...] = (REQUIRED, RECOMMENDED)) -> list[str]:
    return [dep.package for dep, path in check() if path is None and dep.kind in kinds]


def can_install_with_apt() -> bool:
    return shutil.which("apt-get") is not None and shutil.which("pkexec") is not None


def install_command(packages: list[str]) -> list[str]:
    return ["pkexec", "apt-get", "install", "-y", *packages]


def manual_command(packages: list[str]) -> str:
    return "sudo apt install " + " ".join(packages)

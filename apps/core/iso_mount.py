"""
Retro Game Launcher - ISO lemezképek kezelése Wine-os játékokhoz

Az ISO-t root nélkül csatoljuk fel (fuseiso, tartaléknak udisksctl), majd a
játék prefixében a R: meghajtót a felcsatolt lemezre irányítjuk és CD-ROM
típusúnak jelöljük, így a telepítők és a lemezellenőrzések "CD-t" látnak.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from apps.core.game_store import APP_DATA_DIR
from apps.core.logger import get_logger


logger = get_logger(__name__)

MOUNTS_DIR = APP_DATA_DIR / "mounts"

# A Wine a D:, E: ... betűket a gép valódi lemezeihez (pl. USB) rendeli és felülírja,
# ezért az ISO-nak olyan betű kell, amit a Wine nem oszt ki magától.
ISO_DRIVE_LETTER = "r"

_INSTALLER_NAMES = ("setup.exe", "install.exe", "autorun.exe", "launcher.exe")


class IsoMountError(Exception):
    pass


def mount_point_for(slug: str) -> Path:
    return MOUNTS_DIR / slug


# --- több lemezes játékok -------------------------------------------------
#
# A lemezek listája a játék "iso_paths" kulcsában van (1. lemez elöl); az
# "iso_path" a kompatibilitás miatt továbbra is az 1. lemez. Minden lemez a saját
# mappájába csatolódik fel, és lemezcserénél csak az R: meghajtó mutat át a másik
# lemezre: így a futó telepítő nyitott fájljai nem akadályozzák a cserét, és
# oda-vissza is lehet váltani (CD1 -> CD2 -> CD1).


def game_discs(game: dict) -> list[str]:
    """A játék lemezei sorrendben (egylemezes játéknál egyelemű lista, ISO nélkül üres)."""

    discs = [str(path).strip() for path in game.get("iso_paths") or [] if str(path).strip()]

    if not discs and str(game.get("iso_path", "") or "").strip():
        discs = [str(game["iso_path"]).strip()]

    return discs


def disc_mount_point(slug: str, index: int) -> Path:
    """Az index. lemez (0-tól) felcsatolási mappája; az 1. lemezé a régi, megszokott hely."""

    return mount_point_for(slug if index == 0 else f"{slug}--cd{index + 1}")


def all_disc_mount_points(slug: str, count: int) -> list[Path]:
    return [disc_mount_point(slug, index) for index in range(max(count, 1))]


def disc_label(iso_path: str, index: int) -> str:
    return f"{index + 1}. lemez – {Path(iso_path).name}"


def insert_disc(iso_path: str | Path, slug: str, index: int, prefix: Path) -> Path:
    """
    "Behelyezi" a lemezt: felcsatolja (ha még nincs) a saját mappájába, és a
    prefix R: meghajtóját rá irányítja. Visszaadja a felcsatolt mappát.
    """

    mounted = mount_iso(iso_path, disc_mount_point(slug, index))
    link_cdrom_drive(prefix, mounted)
    logger.info("Lemezcsere: %s -> %s", disc_label(str(iso_path), index), mounted)
    return mounted


def mount_iso(iso_path: str | Path, mount_point: Path) -> Path:
    """
    Felcsatolja az ISO-t, és visszaadja azt a mappát, ahol a tartalma látszik.
    Ha már fel van csatolva, nem csinál semmit.
    """

    iso = Path(iso_path)

    if not iso.is_file():
        raise IsoMountError(f"Az ISO nem található: {iso}")

    if os.path.ismount(mount_point):
        return mount_point

    mount_point.mkdir(parents=True, exist_ok=True)

    errors = []

    if shutil.which("fuseiso"):
        result = subprocess.run(
            ["fuseiso", "-p", str(iso), str(mount_point)],
            capture_output=True,
            text=True,
            timeout=60,
        )

        if result.returncode == 0 and os.path.ismount(mount_point):
            return mount_point

        errors.append(f"fuseiso: {result.stderr.strip() or result.returncode}")

    if shutil.which("udisksctl"):
        mounted = _mount_with_udisks(iso)

        if mounted is not None:
            return mounted

        errors.append("udisksctl: a felcsatolás nem sikerült")

    if not errors:
        errors.append("sem a fuseiso, sem az udisksctl nincs telepítve")

    raise IsoMountError("Az ISO felcsatolása nem sikerült (" + "; ".join(errors) + ")")


def _mount_with_udisks(iso: Path) -> Path | None:
    loop = subprocess.run(
        ["udisksctl", "loop-setup", "--read-only", "-f", str(iso)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    # "Mapped file ... as /dev/loop3."
    match = re.search(r"(/dev/loop\d+)", loop.stdout)

    if loop.returncode != 0 or not match:
        return None

    mount = subprocess.run(
        ["udisksctl", "mount", "-b", match.group(1)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    # "Mounted /dev/loop3 at /run/media/user/LABEL" (vagy "already mounted at ...")
    path_match = re.search(r" at `?'?(/[^\n'`]+)", mount.stdout + mount.stderr)

    if path_match and Path(path_match.group(1).rstrip(".")).is_dir():
        return Path(path_match.group(1).rstrip("."))

    return None


def unmount_iso(mount_point: Path) -> None:
    if not os.path.ismount(mount_point):
        return

    try:
        subprocess.run(
            ["fusermount3", "-u", str(mount_point)],
            check=False,
            capture_output=True,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        logger.warning("Az ISO leválasztása nem sikerült: %s", error)


def link_cdrom_drive(prefix: Path, source: Path, letter: str = ISO_DRIVE_LETTER) -> None:
    """A prefix ISO-meghajtóját (alapból R:) a felcsatolt lemezre irányítja."""

    devices = Path(prefix) / "dosdevices"
    devices.mkdir(parents=True, exist_ok=True)

    link = devices / f"{letter}:"

    if link.is_symlink() or link.exists():
        if link.is_dir() and not link.is_symlink():
            return  # valódi mappa, nem írjuk felül

        link.unlink()

    link.symlink_to(source)


def find_installer(root: Path) -> Path | None:
    """
    Megkeresi az ISO telepítőjét: először az autorun.inf "open=" sorát nézi,
    utána a szokásos neveket (setup.exe, install.exe ...) a gyökérben.
    """

    root = Path(root)

    try:
        entries = {child.name.lower(): child for child in root.iterdir()}
    except OSError:
        return None

    autorun = entries.get("autorun.inf")

    if autorun is not None:
        try:
            text = autorun.read_text(encoding="latin-1")
        except OSError:
            text = ""

        match = re.search(r"^\s*open\s*=\s*\"?([^\"\r\n,]+?\.exe)", text, re.IGNORECASE | re.MULTILINE)

        if match:
            relative = [part for part in re.split(r"[\\/]+", match.group(1).strip()) if part]
            current = root

            for part in relative:
                try:
                    current = next(
                        child for child in current.iterdir() if child.name.lower() == part.lower()
                    )
                except (StopIteration, OSError):
                    current = None
                    break

            if current is not None and current.is_file():
                return current

    for name in _INSTALLER_NAMES:
        if name in entries:
            return entries[name]

    for name, path in sorted(entries.items()):
        if name.endswith(".exe") and re.search(r"(setup|install|telep)", name):
            return path

    return None

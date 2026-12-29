"""
Retro Game Launcher - ISO lemezképek kezelése Wine-os játékokhoz

Az ISO-t root nélkül csatoljuk fel (fuseiso, tartaléknak udisksctl), majd a
játék prefixében a R: meghajtót a felcsatolt lemezre irányítjuk és CD-ROM
típusúnak jelöljük, így a telepítők és a lemezellenőrzések "CD-t" látnak.
"""

from __future__ import annotations

import errno
import os
import re
import shutil
import subprocess
from pathlib import Path

from apps.core.game_store import APP_DATA_DIR
from apps.core.logger import get_logger


logger = get_logger(__name__)

MOUNTS_DIR = APP_DATA_DIR / "mounts"

# Írható lemez (átfedés): a lemezről futó régi játékok gyakran írásra nyitják meg a
# saját fájljaikat a CD-n (pl. a DCCD002 Lords of the Realms 2 demója: status.txt).
# A Windows 95 CD-kezelője ezt engedte, a Wine (mint az NT-alapú Windowsok) nem, és a
# játék elakad. A fuse-overlayfs a csak olvasható lemez fölé egy írható réteget tesz:
# a játék a lemezt írhatónak látja, a változások játékonként ide kerülnek, az ISO
# érintetlen marad (hasonló, mint a Vista óta a Windows VirtualStore-ja).
DISC_CHANGES_DIR = APP_DATA_DIR / "disc-changes"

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


def disc_exists(source: str | Path) -> bool:
    """A lemez forrása (ISO fájl vagy mappa) létezik-e."""

    path = Path(str(source)).expanduser()
    return path.is_file() or path.is_dir()


def is_folder_disc(source: str | Path) -> bool:
    return Path(str(source)).expanduser().is_dir()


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

    if iso.is_dir():
        # Mappa mint lemez (pl. egy CD másolata): nincs mit felcsatolni, az R: meghajtó
        # közvetlenül a mappára mutat.
        return iso

    if not iso.is_file():
        raise IsoMountError(f"Az ISO nem található: {iso}")

    # Ha a fuseiso folyamat elhalt, a mappa "Transport endpoint is not connected"
    # állapotban marad: ezt előbb le kell választani, különben nem lehet újra csatolni.
    release_stale_mount(mount_point)

    if os.path.ismount(mount_point):
        return mount_point

    errors = []

    # Elsődleges: a rendszer saját csatolása (udisks, loop-eszköz), ugyanaz, amit a
    # Dolphin "Mount ISO" művelete használ. Így a Wine valódi CD-ROM-nak látja, kötetcímkével
    # és sorozatszámmal; a sima mappába csatolt (fuseiso) lemeznél ezek hiányoznak.
    if shutil.which("udisksctl"):
        mounted = _mount_with_udisks(iso, mount_point)

        if mounted is not None:
            return mounted

        errors.append("udisksctl: a felcsatolás nem sikerült")

    mount_point.mkdir(parents=True, exist_ok=True)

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

    if not errors:
        errors.append("sem az udisksctl, sem a fuseiso nincs telepítve")

    raise IsoMountError("Az ISO felcsatolása nem sikerült (" + "; ".join(errors) + ")")


def _loop_device_for(iso: Path) -> str | None:
    """A már létező loop-eszköz az ISO-hoz (pl. a Dolphin csatolásából), ha van."""

    try:
        target = str(iso.resolve())
    except OSError:
        return None

    for backing in sorted(Path("/sys/block").glob("loop*/loop/backing_file")):
        try:
            if backing.read_text(encoding="utf-8", errors="replace").strip() == target:
                return f"/dev/{backing.parent.parent.name}"
        except OSError:
            continue

    return None


def _mount_path_of(device: str) -> Path | None:
    """Hová van az eszköz felcsatolva (/proc/mounts), ha fel van."""

    try:
        lines = Path("/proc/mounts").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None

    for line in lines:
        parts = line.split(" ")

        if len(parts) > 1 and parts[0] == device:
            # a szóközök "\040" formában vannak
            return Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), parts[1]))

    return None


def device_for_mount(source: Path) -> str | None:
    """A felcsatolt mappa blokkeszköze (pl. /dev/loop0), ha az udisks csatolta."""

    try:
        lines = Path("/proc/mounts").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None

    wanted = str(source)

    for line in lines:
        parts = line.split(" ")

        if len(parts) > 1 and parts[0].startswith("/dev/loop"):
            path = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), parts[1])

            if path == wanted:
                return parts[0]

    return None


# Az udisks alapból 0400/0500 jogokkal csatolja az ISO-t. A lemez így is csak olvasható
# (ro), de a fölé tett írható réteg (fuse-overlayfs) átveszi ezeket a jogokat, és a
# fájlt írásra nem engedi megnyitni; 0644/0755-tel a réteg a fájlt írható másolatba veszi.
_UDISKS_ISO_OPTIONS = "mode=0644,dmode=0755"


def _owner_writable_view(path: Path) -> bool:
    try:
        return bool(path.stat().st_mode & 0o200)
    except OSError:
        return False


def _remount_permissive(lower: Path) -> bool:
    """A szigorú jogokkal (0400) felcsatolt lemezt 0644/0755-tel csatolja újra, ha nem foglalt."""

    device = device_for_mount(lower)

    if device is None or shutil.which("udisksctl") is None:
        return False

    try:
        unmount = subprocess.run(["udisksctl", "unmount", "-b", device], capture_output=True, text=True, timeout=30)

        if unmount.returncode != 0:
            logger.warning("A lemez nem csatolható újra (foglalt?): %s", unmount.stderr.strip())
            return False

        mount = subprocess.run(
            ["udisksctl", "mount", "-b", device, "-o", _UDISKS_ISO_OPTIONS],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        logger.warning("A lemez újracsatolása nem sikerült: %s", error)
        return False

    if mount.returncode != 0:
        logger.warning("A lemez újracsatolása nem sikerült: %s", mount.stderr.strip())
        return False

    return True


def _loop_marker(mount_point: Path) -> Path:
    return mount_point.with_name(mount_point.name + ".loop")


def _mount_with_udisks(iso: Path, mount_point: Path) -> Path | None:
    """
    A Dolphinhoz hasonlóan udisksctl-lel csatol (loop-eszköz + /media/<felhasználó>/<címke>).
    Ha az ISO már fel van csatolva (pl. a Dolphinból), azt használja és nem csatol újra.
    Csak az általunk létrehozott loop-eszközt jegyezzük fel, így azt választjuk le később.
    """

    device = _loop_device_for(iso)
    created = False

    if device is None:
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

        device = match.group(1)
        created = True

    existing = _mount_path_of(device)

    if existing is not None and existing.is_dir():
        mounted_at = existing
    else:
        mount = subprocess.run(
            ["udisksctl", "mount", "-b", device, "-o", _UDISKS_ISO_OPTIONS],
            capture_output=True,
            text=True,
            timeout=60,
        )
        # "Mounted /dev/loop3 at /run/media/user/LABEL" (vagy "already mounted at ...")
        path_match = re.search(r" at `?'?(/[^\n'`]+)", mount.stdout + mount.stderr)
        mounted_at = Path(path_match.group(1).rstrip(".")) if path_match else None

        if mounted_at is None or not mounted_at.is_dir():
            if created:
                subprocess.run(["udisksctl", "loop-delete", "-b", device], capture_output=True, timeout=30)

            return None

    if created:
        try:
            mount_point.parent.mkdir(parents=True, exist_ok=True)
            _loop_marker(mount_point).write_text(device, encoding="utf-8")
        except OSError as error:
            logger.warning("A loop-eszköz feljegyzése nem sikerült: %s", error)

    return mounted_at


def _unmount_with_udisks(mount_point: Path) -> bool:
    marker = _loop_marker(mount_point)

    try:
        device = marker.read_text(encoding="utf-8").strip()
    except OSError:
        return False

    if shutil.which("udisksctl") and device:
        subprocess.run(["udisksctl", "unmount", "-b", device], capture_output=True, timeout=30)
        subprocess.run(["udisksctl", "loop-delete", "-b", device], capture_output=True, timeout=30)

    marker.unlink(missing_ok=True)
    return True


def is_stale_mount(mount_point: Path) -> bool:
    """Elhalt FUSE-csatolás: a mappa létezik, de nem érhető el (ENOTCONN)."""

    try:
        os.stat(mount_point)
    except OSError as error:
        return error.errno == errno.ENOTCONN

    return False


def release_stale_mount(mount_point: Path) -> None:
    """Az elhalt FUSE-csatolást (lusta leválasztással) eltávolítja."""

    if not is_stale_mount(mount_point):
        return

    logger.warning("Elhalt ISO-csatolás, leválasztás: %s", mount_point)

    for command in (["fusermount3", "-uz", str(mount_point)], ["fusermount", "-uz", str(mount_point)]):
        if shutil.which(command[0]):
            try:
                subprocess.run(command, check=False, capture_output=True, timeout=20)
            except (OSError, subprocess.TimeoutExpired) as error:
                logger.warning("Az elhalt csatolás leválasztása nem sikerült: %s", error)
            break


def unmount_iso(mount_point: Path) -> None:
    # Előbb az írható réteget, különben a lemez foglalt.
    _unmount_overlay(mount_point)

    if _unmount_with_udisks(mount_point):
        return

    release_stale_mount(mount_point)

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


def overlay_available() -> bool:
    return shutil.which("fuse-overlayfs") is not None


def overlay_mount_point(mount_point: Path) -> Path:
    """Az írható (átfedéses) nézet mappája a lemez csatolási mappája mellett."""

    return mount_point.with_name(mount_point.name + ".rw")


def disc_changes_dir(slug: str) -> Path:
    return DISC_CHANGES_DIR / slug


def _escape_overlay_path(path: Path) -> str:
    # A fuse-overlayfs -o értékében a vessző és a kettőspont elválasztó.
    return str(path).replace("\\", "\\\\").replace(",", "\\,").replace(":", "\\:")


def writable_disc(lower: Path, mount_point: Path, slug: str) -> Path:
    """
    A felcsatolt (csak olvasható) lemez fölé írható réteget tesz, és visszaadja az
    írható nézetet. Ha a fuse-overlayfs nincs telepítve vagy nem sikerül, a lemezt
    adja vissza változatlanul (a játék csak olvashatóan látja).
    """

    if not overlay_available():
        logger.warning("A fuse-overlayfs nincs telepítve: a lemez csak olvasható marad.")
        return lower

    merged = overlay_mount_point(mount_point)
    release_stale_mount(merged)

    if os.path.ismount(merged):
        return merged

    # Szigorú jogokkal (pl. a Dolphinból vagy régebbi launcherből) felcsatolt lemez:
    # újracsatolás, különben a réteg sem engedi írni a fájlokat.
    if not _owner_writable_view(lower) and _remount_permissive(lower):
        logger.info("A lemez újracsatolva írható jogokkal: %s", lower)

    changes = disc_changes_dir(slug) / mount_point.name
    upper = changes / "upper"
    work = changes / "work"

    try:
        for folder in (upper, work, merged):
            folder.mkdir(parents=True, exist_ok=True)

        options = (
            f"lowerdir={_escape_overlay_path(lower)},"
            f"upperdir={_escape_overlay_path(upper)},"
            f"workdir={_escape_overlay_path(work)}"
        )
        result = subprocess.run(
            ["fuse-overlayfs", "-o", options, str(merged)],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        logger.warning("Az írható lemez (átfedés) nem jött létre: %s", error)
        return lower

    if result.returncode != 0 or not os.path.ismount(merged):
        logger.warning("Az írható lemez (átfedés) nem jött létre: %s", result.stderr.strip())
        return lower

    logger.info("Írható lemez: %s (változások: %s)", merged, upper)
    return merged


def _unmount_overlay(mount_point: Path) -> None:
    merged = overlay_mount_point(mount_point)
    release_stale_mount(merged)

    if os.path.ismount(merged):
        try:
            subprocess.run(["fusermount3", "-u", str(merged)], capture_output=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired) as error:
            logger.warning("Az írható lemez leválasztása nem sikerült: %s", error)

    try:
        if merged.is_dir() and not os.path.ismount(merged):
            merged.rmdir()
    except OSError:
        pass


def link_cdrom_drive(
    prefix: Path, source: Path, letter: str = ISO_DRIVE_LETTER, device_source: Path | None = None
) -> None:
    """
    A prefix ISO-meghajtóját (alapból R:) a felcsatolt lemezre irányítja. Írható
    nézetnél (átfedés) a device_source az eredeti lemez: a kötetcímke onnan jön.
    """

    devices = Path(prefix) / "dosdevices"
    devices.mkdir(parents=True, exist_ok=True)

    link = devices / f"{letter}:"

    if link.is_symlink() or link.exists():
        if link.is_dir() and not link.is_symlink():
            return  # valódi mappa, nem írjuk felül

        link.unlink()

    link.symlink_to(source)

    # Ha a lemezt az udisks csatolta (loop-eszköz), a Wine a blokkeszközből olvassa a
    # kötetcímkét és a sorozatszámot: ugyanúgy, mint amikor magától veszi fel a meghajtót.
    device_link = devices / f"{letter}::"
    device = device_for_mount(Path(device_source or source))

    if device_link.is_symlink():
        device_link.unlink()

    if device:
        device_link.symlink_to(device)


def resolve_on_disc(root: Path, relative_path: str) -> Path | None:
    return _resolve_on_disc(root, relative_path)


def _resolve_on_disc(root: Path, relative_path: str) -> Path | None:
    """A lemezen lévő (Windows-stílusú, kis-nagybetűtől független) útvonal feloldása."""

    current = root

    for part in (part for part in re.split(r"[\\/]+", relative_path.strip()) if part):
        try:
            current = next(child for child in current.iterdir() if child.name.lower() == part.lower())
        except (StopIteration, OSError):
            return None

    return current if current.is_file() else None


# Az InstallShield 3-5 telepítő (setup.exe) mellett ezek közül legalább egy ott van.
_INSTALLSHIELD_MARKERS = ("data1.cab", "_inst32i.ex_", "setup.ins", "setup.inx", "_setup.dll")

# Ezekben a mappákban kiegészítők telepítői vannak (DirectX, Internet Explorer, javítások),
# nem a játéké.
_SKIPPED_DIRS = ("directx", "dx", "ie", "patches", "patch", "extras", "redist", "_help", "sw")


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="latin-1")
    except OSError:
        return ""


def _setup_now_installer(root: Path, entries: dict[str, Path]) -> Path | None:
    """
    A "Setup.Now" autorun-menü (pl. Worms 2) a Now.ini [Setup] EXE= sorából indítja a
    játék valódi telepítőjét; ezt olvassuk ki a menü megkerülésével.
    """

    now_ini = entries.get("now.ini")

    if now_ini is None:
        return None

    section = re.search(r"^\s*\[setup\]\s*$(.*?)(?=^\s*\[|\Z)", _read_text(now_ini),
                        re.IGNORECASE | re.MULTILINE | re.DOTALL)
    match = section and re.search(r"^\s*exe\s*=\s*\"?([^\"\r\n]+?\.exe)", section.group(1),
                                  re.IGNORECASE | re.MULTILINE)

    return _resolve_on_disc(root, match.group(1)) if match else None


def _is_menu_program(target: Path, entries: dict[str, Path]) -> bool:
    """
    Az autorun egy Flash/Shockwave-menüre mutat-e (nem a telepítőre). Ezek a menük Wine
    alatt a Flash/Shockwave Player telepítését kérik, és nem használhatók.
    """

    name = target.name.lower()

    if name.endswith(".now.exe"):
        return True

    flash_files = ("swflash.ocx", "flash.ocx", "swdir.dll")
    return any(flash in entries for flash in flash_files)


def _installshield_setup(root: Path, depth: int = 3) -> Path | None:
    """Az első InstallShield-telepítő (setup.exe a .cab-jai mellett) az almappákban."""

    queue = [(root, 0)]

    while queue:
        folder, level = queue.pop(0)

        try:
            children = sorted(folder.iterdir(), key=lambda child: child.name.lower())
        except OSError:
            continue

        names = {child.name.lower(): child for child in children}

        if "setup.exe" in names and any(marker in names for marker in _INSTALLSHIELD_MARKERS):
            return names["setup.exe"]

        if level < depth:
            queue.extend(
                (child, level + 1)
                for child in children
                if child.is_dir() and child.name.lower() not in _SKIPPED_DIRS
            )

    return None


def find_installer(root: Path, preferred: str | None = None) -> Path | None:
    """
    Megkeresi az ISO telepítőjét, ebben a sorrendben:

    1. a profil által megadott útvonal (`preferred`, a lemez gyökeréhez viszonyítva),
    2. a "Setup.Now" menü Now.ini fájljában megadott telepítő,
    3. az autorun.inf "open=" sora, ha az nem egy Flash/Shockwave-menü,
    4. menü esetén az almappák InstallShield-telepítője,
    5. a szokásos nevek (setup.exe, install.exe ...) a gyökérben.
    """

    root = Path(root)

    if preferred:
        found = _resolve_on_disc(root, preferred)

        if found is not None:
            return found

    try:
        entries = {child.name.lower(): child for child in root.iterdir()}
    except OSError:
        return None

    found = _setup_now_installer(root, entries)

    if found is not None:
        return found

    autorun = entries.get("autorun.inf")

    if autorun is not None:
        match = re.search(r"^\s*open\s*=\s*\"?([^\"\r\n,]+?\.exe)", _read_text(autorun),
                          re.IGNORECASE | re.MULTILINE)
        found = _resolve_on_disc(root, match.group(1)) if match else None

        if found is not None:
            if not _is_menu_program(found, entries):
                return found

            # A menü mellett a gyökérben lévő setup.exe gyakran a menü saját telepítője
            # (pl. Visual Basic-futtatókörnyezet), ezért előbb az almappákat nézzük.
            logger.info("Az autorun egy menüprogram (%s), a valódi telepítőt keresem", found.name)
            found = _installshield_setup(root)

            if found is not None:
                return found

    for name in _INSTALLER_NAMES:
        if name in entries:
            return entries[name]

    for name, path in sorted(entries.items()):
        if name.endswith(".exe") and re.search(r"(setup|install|telep)", name):
            return path

    return None


# --- ISO készítése mappából -------------------------------------------------


def iso_maker_command() -> list[str] | None:
    """Az ISO-készítő program parancsa (genisoimage / mkisofs / xorriso), ha van."""

    for name in ("genisoimage", "mkisofs"):
        found = shutil.which(name)

        if found:
            return [found]

    xorriso = shutil.which("xorriso")

    if xorriso:
        return [xorriso, "-as", "mkisofs"]

    return None


def default_volume_label(folder: str | Path) -> str:
    """A mappa nevéből ISO kötetcímke (nagybetű, csak A-Z 0-9 _, legfeljebb 32 karakter)."""

    label = re.sub(r"[^A-Z0-9_]+", "_", Path(folder).name.upper()).strip("_")
    return (label or "DISC")[:32]


def make_iso_from_folder(folder: str | Path, output: str | Path, label: str | None = None) -> Path:
    """
    A mappa tartalmából ISO 9660 lemezképet készít (Joliet + Rock Ridge, hogy a hosszú
    és kisbetűs nevek is megmaradjanak). A kimenet nem lehet a forrásmappában.
    """

    folder = Path(folder).expanduser()
    output = Path(output).expanduser()

    if not folder.is_dir():
        raise IsoMountError(f"A mappa nem található: {folder}")

    command = iso_maker_command()

    if command is None:
        raise IsoMountError(
            "Nincs ISO-készítő program. Telepítés: sudo apt install genisoimage"
        )

    try:
        output.resolve().relative_to(folder.resolve())
    except ValueError:
        pass
    else:
        raise IsoMountError("Az ISO nem készülhet a forrásmappán belülre.")

    result = subprocess.run(
        [
            *command,
            "-quiet",
            "-iso-level", "3",
            "-J", "-joliet-long", "-R",
            "-V", label or default_volume_label(folder),
            "-o", str(output),
            str(folder),
        ],
        capture_output=True,
        text=True,
        timeout=1800,
    )

    if result.returncode != 0 or not output.is_file():
        output.unlink(missing_ok=True)
        raise IsoMountError(
            "Az ISO készítése nem sikerült: " + (result.stderr.strip() or str(result.returncode))
        )

    logger.info("ISO elkészült: %s (%s)", output, folder)
    return output

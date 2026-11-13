"""
Retro Game Launcher - crack / javítófájlok bemásolása a játék mappájába

A forrás lehet ISO lemezkép vagy mappa; a benne lévő (al)mappa tartalma a játék
mappájába kerül, ugyanarra a relatív útvonalra (Bin32/Crysis.exe -> Bin32/Crysis.exe).
A felülírt fájlokról `<név>.orig` másolat készül, a változásokat egy jegyzék rögzíti
a célmappában, így az eredeti állapot visszaállítható. A .nfo/.txt fájlokat is
bemásoljuk, a szövegüket pedig megmutatjuk, mert a készítők ott írják le a
kézzel elvégzendő lépéseket.
"""

from __future__ import annotations

import filecmp
import json
import shutil
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from apps.core import iso_mount
from apps.core.logger import get_logger


logger = get_logger(__name__)

MANIFEST_NAME = ".rgl-crack-manifest.json"
BACKUP_SUFFIX = ".orig"
TEXT_SUFFIXES = (".nfo", ".txt", ".diz")


class CrackError(Exception):
    pass


@dataclass(frozen=True)
class CrackItem:
    relative: Path
    source: Path
    target: Path
    exists: bool      # a célban már van ilyen fájl (felülírás lesz)
    identical: bool   # és a tartalma is ugyanaz (nem kell másolni)


def default_target(game: dict, prefix_drive_c: Path | None) -> Path | None:
    """
    A játék gyökérmappája: Wine-os játéknál a Program Files alatti játékmappa
    (pl. .../Crytek/Crysis), egyébként az indítófájl mappája.
    """

    text = str(game.get("executable_path", "") or "").strip()

    if not text:
        return None

    executable = Path(text).expanduser()

    if prefix_drive_c is not None:
        try:
            parts = executable.relative_to(prefix_drive_c).parts
        except ValueError:
            parts = ()

        if len(parts) >= 4 and parts[0].lower() in ("program files", "program files (x86)"):
            folder = prefix_drive_c / parts[0] / parts[1] / parts[2]

            if folder.is_dir():
                return folder

    return executable.parent if executable.parent.is_dir() else None


@contextmanager
def open_source(source: str, subfolder: str = "", slug: str = "crack"):
    """
    Megnyitja a forrást és a benne lévő almappát; ISO-t ideiglenesen felcsatol.
    Használat: `with open_source(...) as root:` - kilépéskor az ISO leválik.
    """

    path = Path(source).expanduser()
    mount_point = None
    base = path

    if path.is_file() and path.suffix.lower() in (".iso", ".img", ".bin"):
        mount_point = iso_mount.MOUNTS_DIR / f"crack-{slug}"

        try:
            base = iso_mount.mount_iso(path, mount_point)
        except iso_mount.IsoMountError as error:
            raise CrackError(str(error)) from error
    elif not path.is_dir():
        raise CrackError(f"A forrás nem található, vagy nem ISO és nem mappa: {path}")

    try:
        root = (base / subfolder.strip("/")) if subfolder.strip("/") else base

        if not root.is_dir():
            raise CrackError(f"A forrásban nincs ilyen mappa: {subfolder}")

        yield root
    finally:
        if mount_point is not None and base == mount_point:
            iso_mount.unmount_iso(mount_point)


def detect_subfolder(base: Path, target_root: Path) -> str | None:
    """
    Megkeresi a forrás azon első szintű mappáját, amelynek a fájljai a játék mappájában
    is léteznek (pl. PROPHET/Bin64/Crysis.exe <-> Crysis/Bin64/Crysis.exe), vagyis
    a crack/javítás mappát. A legtöbb egyező fájlú nyer; nincs egyezés: None.
    """

    best_name, best_count = None, 0

    try:
        folders = sorted(p for p in base.iterdir() if p.is_dir())
    except OSError:
        return None

    for folder in folders:
        count = 0

        for source in folder.rglob("*"):
            if source.is_file() and (target_root / source.relative_to(folder)).is_file():
                count += 1

        if count > best_count:
            best_name, best_count = folder.name, count

    return best_name


def auto_root(base: Path, target_root: Path) -> Path:
    """A forrás gyökere helyett a felismert crack-mappa (ha van)."""

    found = detect_subfolder(base, target_root)
    return base / found if found else base


def plan_copy(source_root: Path, target_root: Path) -> list[CrackItem]:
    """A másolandó fájlok listája (a jegyzék- és biztonsági fájlokat kihagyja)."""

    items = []

    for source in sorted(p for p in source_root.rglob("*") if p.is_file()):
        relative = source.relative_to(source_root)

        if source.name == MANIFEST_NAME or source.name.endswith(BACKUP_SUFFIX):
            continue

        target = target_root / relative
        exists = target.is_file()
        identical = exists and filecmp.cmp(source, target, shallow=False)
        items.append(CrackItem(relative, source, target, exists, identical))

    return items


def read_notes(items: list[CrackItem]) -> str:
    """A .nfo/.txt fájlok szövege (a scene NFO-k CP437 kódolásúak)."""

    chunks = []

    for item in items:
        if item.source.suffix.lower() not in TEXT_SUFFIXES:
            continue

        raw = item.source.read_bytes()

        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp437", errors="replace")

        chunks.append(f"===== {item.relative} =====\n{text.strip()}\n")

    return "\n".join(chunks)


def _load_manifest(target_root: Path) -> dict:
    try:
        data = json.loads((target_root / MANIFEST_NAME).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"replaced": [], "added": []}

    return {"replaced": list(data.get("replaced", [])), "added": list(data.get("added", []))}


def apply_copy(items: list[CrackItem], target_root: Path) -> tuple[int, int]:
    """Bemásolja a fájlokat; visszaadja a (felülírt, új) darabszámot."""

    manifest = _load_manifest(target_root)
    replaced = added = 0

    for item in items:
        if item.identical:
            continue

        item.target.parent.mkdir(parents=True, exist_ok=True)
        relative = item.relative.as_posix()

        if item.exists:
            backup = item.target.with_name(item.target.name + BACKUP_SUFFIX)

            # Az első (eredeti) másolatot nem írjuk felül egy későbbi másolással.
            if not backup.exists():
                shutil.copy2(item.target, backup)

            if relative not in manifest["replaced"]:
                manifest["replaced"].append(relative)

            replaced += 1
        else:
            if relative not in manifest["added"]:
                manifest["added"].append(relative)

            added += 1

        shutil.copy2(item.source, item.target)

    (target_root / MANIFEST_NAME).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return replaced, added


def has_backup(target_root: Path) -> bool:
    manifest = _load_manifest(target_root)
    return bool(manifest["replaced"] or manifest["added"])


def restore_originals(target_root: Path) -> tuple[int, int]:
    """Visszaállítja az eredeti fájlokat; visszaadja a (visszaállított, eltávolított) darabszámot."""

    manifest = _load_manifest(target_root)
    restored = removed = 0

    for relative in manifest["replaced"]:
        target = target_root / relative
        backup = target.with_name(target.name + BACKUP_SUFFIX)

        if backup.is_file():
            shutil.move(backup, target)
            restored += 1

    for relative in manifest["added"]:
        target = target_root / relative

        if target.is_file():
            target.unlink()
            removed += 1

    (target_root / MANIFEST_NAME).unlink(missing_ok=True)

    return restored, removed

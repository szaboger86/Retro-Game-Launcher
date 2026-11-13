"""
Retro Game Launcher - játékonként választható Wine-verziók (runnerek) beszerzése

A profil `wine_runner` kulcsa egy Wine-verziót nevez meg (pl. wine-10.8-staging-amd64),
ami a ~/Games/runners/<név> mappában él. Ha ott nincs meg:
  1. a programcsomagba mellékelt tar.xz-ből kicsomagoljuk (offline is működik),
  2. különben letöltjük a megadott forrásból.
Mindkét esetben ellenőrizzük a fájl SHA256-át, és csak sértetlen archívumot csomagolunk ki.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tarfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from apps.core.logger import get_logger
from apps.core.wine_settings import WINE_RUNNERS_DIR


logger = get_logger(__name__)

# A program gyökere: telepítve /usr/share/retro-game-launcher, forráskódból a projekt mappája.
APP_ROOT = Path(__file__).resolve().parents[2]
BUNDLED_DIRS = (APP_ROOT / "runners", APP_ROOT / "packaging" / "runners")

CHUNK = 1024 * 1024

ProgressCallback = Callable[[int, int, str], None]


class RunnerError(Exception):
    pass


@dataclass(frozen=True)
class RunnerInfo:
    url: str
    sha256: str
    size: int


RUNNERS: dict[str, RunnerInfo] = {
    "wine-10.8-staging-amd64": RunnerInfo(
        url="https://github.com/Kron4ek/Wine-Builds/releases/download/10.8/wine-10.8-staging-amd64.tar.xz",
        sha256="7138f38a474e36c6db44a3aebb32b1f5e811dd3e38b4a016ee3999a0ac798917",
        size=71248664,
    ),
}


def runner_path(name: str) -> Path:
    return WINE_RUNNERS_DIR / name


def is_installed(name: str) -> bool:
    root = runner_path(name)
    return any((root / sub / "wine").is_file() for sub in ("bin", "files/bin"))


def bundled_archive(name: str) -> Path | None:
    for directory in BUNDLED_DIRS:
        archive = directory / f"{name}.tar.xz"

        if archive.is_file():
            return archive

    return None


def _sha256(path: Path, progress: ProgressCallback | None = None, cancelled=None) -> str:
    digest = hashlib.sha256()
    total = path.stat().st_size
    done = 0

    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            if cancelled and cancelled():
                raise RunnerError("Megszakítva.")

            digest.update(chunk)
            done += len(chunk)

            if progress:
                progress(done, total, "Ellenőrzés...")

    return digest.hexdigest()


def _download(info: RunnerInfo, target: Path, progress, cancelled) -> None:
    request = urllib.request.Request(info.url, headers={"User-Agent": "retro-game-launcher"})

    try:
        with urllib.request.urlopen(request, timeout=30) as response, target.open("wb") as out:
            total = int(response.headers.get("Content-Length") or info.size)
            done = 0

            while chunk := response.read(CHUNK):
                if cancelled and cancelled():
                    raise RunnerError("Megszakítva.")

                out.write(chunk)
                done += len(chunk)

                if progress:
                    progress(done, total, "Letöltés...")
    except OSError as error:  # URLError, időtúllépés, lemezhiba
        raise RunnerError(f"A letöltés nem sikerült: {error}") from error


def _extract(archive: Path, name: str, progress, cancelled) -> None:
    """Ideiglenes mappába csomagol ki, majd átnevezi: félig kicsomagolt runner nem maradhat."""

    WINE_RUNNERS_DIR.mkdir(parents=True, exist_ok=True)
    temp = WINE_RUNNERS_DIR / f".extract-{name}"
    shutil.rmtree(temp, ignore_errors=True)
    temp.mkdir()

    try:
        with tarfile.open(archive, "r:xz") as tar:
            members = tar.getmembers()

            for number, member in enumerate(members, start=1):
                if cancelled and cancelled():
                    raise RunnerError("Megszakítva.")

                tar.extract(member, temp, filter="data")  # a mappán kívülre írást elutasítja

                if progress and number % 200 == 0:
                    progress(number, len(members), "Kicsomagolás...")

        extracted = temp / name

        if not extracted.is_dir():
            raise RunnerError(f"Az archívum nem a várt mappát ({name}) tartalmazza.")

        final = runner_path(name)
        shutil.rmtree(final, ignore_errors=True)
        os.replace(extracted, final)
    except (tarfile.TarError, OSError) as error:
        raise RunnerError(f"A kicsomagolás nem sikerült: {error}") from error
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def ensure_runner(
    name: str,
    progress: ProgressCallback | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> Path:
    """
    Gondoskodik róla, hogy a runner megvan; visszaadja a mappáját.
    RunnerError-t dob, ha ismeretlen, nem szerezhető be, vagy sérült.
    """

    if is_installed(name):
        return runner_path(name)

    info = RUNNERS.get(name)

    if info is None:
        raise RunnerError(f"Ismeretlen Wine-verzió: {name}")

    archive = bundled_archive(name)
    downloaded = None

    try:
        if archive is None:
            WINE_RUNNERS_DIR.mkdir(parents=True, exist_ok=True)
            downloaded = WINE_RUNNERS_DIR / f".{name}.tar.xz.part"
            _download(info, downloaded, progress, cancelled)
            archive = downloaded

        if archive.stat().st_size != info.size and archive is downloaded:
            raise RunnerError("A letöltött fájl mérete nem egyezik a várttal.")

        if _sha256(archive, progress, cancelled) != info.sha256:
            raise RunnerError(
                "Az ellenőrzőösszeg nem egyezik: a fájl sérült vagy megváltozott, nem csomagolom ki."
            )

        _extract(archive, name, progress, cancelled)
    finally:
        if downloaded is not None:
            downloaded.unlink(missing_ok=True)

    if not is_installed(name):
        raise RunnerError("A kicsomagolás után sem található a wine futtatható fájl.")

    logger.info("Wine-runner előkészítve: %s", runner_path(name))
    return runner_path(name)


def needed_runner(settings: dict | None) -> str | None:
    """A profil által kért, ismert, de még hiányzó runner neve (egyébként None)."""

    name = str((settings or {}).get("wine_runner", "") or "").strip()

    if not name or Path(name).is_absolute() or name not in RUNNERS or is_installed(name):
        return None

    return name

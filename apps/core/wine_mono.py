"""
Retro Game Launcher - Wine Mono (.NET-futtatókörnyezet) telepítése a prefixbe

A launcher a prefix létrehozásakor a Wine Mono telepítő ablakát kikapcsolja
(WINEDLLOVERRIDES=mscoree=), mert a legtöbb játéknak nem kell. Amelyik profil
kéri ("wine_mono": True, pl. a Worms 2 Plus .NET-es segédprogramjai), annál ez
a modul pótolja: a használt Wine-hoz illő verziót letölti a Wine saját
gyorsítótárába (~/.cache/wine, ezt a Wine is használja), és csendben feltelepíti.

A szükséges verziót a Wine appwiz.cpl fájlja tartalmazza ("wine-mono-9.4.0-x86.msi"),
így a rendszer Wine-jához és a letöltött Wine-verziókhoz is a megfelelő kerül.

Az első indítás varázslója (Wine-verziók oldal) a telepítőket előre is letöltheti,
így a játék telepítésekor már nem kell internet.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import urllib.request
from pathlib import Path
from typing import Callable

from apps.core.logger import get_logger


logger = get_logger(__name__)

MONO_CACHE_DIR = Path.home() / ".cache" / "wine"
MONO_URL = "https://dl.winehq.org/wine/wine-mono/{version}/wine-mono-{version}-x86.msi"

_MSI_NAME = re.compile(rb"w\x00i\x00n\x00e\x00-\x00m\x00o\x00n\x00o\x00-\x00((?:[0-9]\x00|\.\x00)+)")


class WineMonoError(Exception):
    pass


def is_installed(prefix: Path) -> bool:
    return (Path(prefix) / "drive_c" / "windows" / "mono" / "mono-2.0").is_dir()


def _appwiz_candidates(runner_bin: Path | None) -> list[Path]:
    candidates: list[Path] = []

    if runner_bin is not None:
        candidates += sorted((runner_bin.parent / "lib").glob("wine/*-windows/appwiz.cpl"))
        candidates += sorted((runner_bin.parent / "lib64").glob("wine/*-windows/appwiz.cpl"))

    # A rendszer Wine-ja (Debian: /usr/lib/<arch>/wine, más disztribúciók: /usr/lib/wine).
    candidates += sorted(Path("/usr/lib").glob("*/wine/*-windows/appwiz.cpl"))
    candidates += sorted(Path("/usr/lib").glob("wine/*-windows/appwiz.cpl"))
    candidates += sorted(Path("/usr/lib64").glob("wine/*-windows/appwiz.cpl"))
    candidates += sorted(Path("/opt").glob("wine*/lib*/wine/*-windows/appwiz.cpl"))

    return candidates


def required_version(runner_bin: Path | None = None) -> str | None:
    """A Wine által elvárt Wine Mono verzió (pl. "9.4.0"), az appwiz.cpl-ből kiolvasva."""

    for path in _appwiz_candidates(runner_bin):
        try:
            match = _MSI_NAME.search(path.read_bytes())
        except OSError:
            continue

        if match:
            return match.group(1).replace(b"\x00", b"").decode("ascii").rstrip(".")

    return None


def cached_file(version: str) -> Path | None:
    """A gyorsítótárban lévő telepítő, ha már le van töltve."""

    target = MONO_CACHE_DIR / f"wine-mono-{version}-x86.msi"
    return target if target.is_file() and target.stat().st_size > 0 else None


def wine_versions() -> list[tuple[str, Path | None]]:
    """
    A gépen használható Wine-ok (felirat, bin mappa; None = a rendszer Wine-ja):
    a rendszer Wine-ja (ha van) és a ~/Games/runners alá letöltött Wine-verziók.
    """

    from apps.core import wine_runners

    result: list[tuple[str, Path | None]] = []

    if shutil.which("wine"):
        result.append(("A rendszer Wine-ja", None))

    for name in wine_runners.RUNNERS:
        if wine_runners.is_installed(name):
            root = wine_runners.runner_path(name)
            bin_dir = next(
                (root / sub for sub in ("bin", "files/bin") if (root / sub / "wine").is_file()), None
            )
            result.append((name, bin_dir))

    return result


def download(version: str, output: Callable[[str], None] | None = None) -> Path:
    """Letölti a telepítőt a ~/.cache/wine mappába (ha még nincs ott); visszaadja az útvonalát."""

    cached = cached_file(version)

    if cached is not None:
        return cached

    target = MONO_CACHE_DIR / f"wine-mono-{version}-x86.msi"

    MONO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    url = MONO_URL.format(version=version)
    partial = target.with_suffix(".msi.part")

    if output:
        output(f"[Wine Mono letöltése: {url}]")

    request = urllib.request.Request(url, headers={"User-Agent": "retro-game-launcher"})

    try:
        with urllib.request.urlopen(request, timeout=30) as response, partial.open("wb") as out:
            shutil.copyfileobj(response, out, 1024 * 1024)
    except OSError as error:
        partial.unlink(missing_ok=True)
        raise WineMonoError(f"A Wine Mono {version} letöltése nem sikerült: {error}") from error

    partial.replace(target)
    return target


def install(
    prefix: Path,
    env: dict,
    runner_bin: Path | None = None,
    output: Callable[[str], None] | None = None,
) -> bool:
    """
    Feltelepíti a Wine Monót a prefixbe, ha még nincs benne. Igaz, ha most települt.
    Hibánál WineMonoError (a letöltés vagy a telepítés nem sikerült).
    """

    if is_installed(prefix):
        return False

    version = required_version(runner_bin)

    if version is None:
        raise WineMonoError("Nem derült ki, melyik Wine Mono verzió kell ehhez a Wine-hoz.")

    msi = download(version, output)

    if output:
        output(f"$ wine msiexec /i {msi} /qn")

    try:
        result = subprocess.run(
            ["wine", "msiexec", "/i", str(msi), "/qn"],
            env=dict(env, WINEDEBUG="-all"),
            capture_output=True,
            text=True,
            errors="replace",
            timeout=600,
        )
        subprocess.run(["wineserver", "-w"], env=env, capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise WineMonoError(f"A Wine Mono telepítése nem sikerült: {error}") from error

    if not is_installed(prefix):
        raise WineMonoError(
            f"A Wine Mono telepítése nem sikerült (msiexec kilépési kód: {result.returncode})."
        )

    logger.info("Wine Mono %s telepítve: %s", version, prefix)
    return True

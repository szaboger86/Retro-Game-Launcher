"""
Retro Game Launcher verzióinformációk.

A verzió a git tag-ből jön (v0.8.1 -> 0.8.1), kézzel nem kell karbantartani. Verzióemeléskor
elég a kiadás commitjára tag-et tenni: git tag -a v0.8.2 -m "..." (lásd docs/VERZIOZAS.md).
A .deb build, az AppStream metainfo, a Névjegy ablak és a dokumentációs verzió ebből az
egy értékből dolgozik.

A verzió forrásai, ebben a sorrendben:
1. _FROZEN_VERSION: a csomagba kerülő másolatba a packaging/deb/build_deb.sh írja be
   (a telepített programban nincs git);
2. a git-repó: `git describe` (fejlesztés közben);
3. _ARCHIVE_DESCRIBE: a `git archive` tölti ki (.gitattributes: export-subst), így a
   .git nélküli build-mappában is megvan;
4. "0.0.0+ismeretlen", ha egyik sem elérhető.

A tag utáni commitoknál a verzió "0.8.1+5.gabc1234" (5 commit a v0.8.1 óta), pontosan a
tag-en állva "0.8.1".
"""

import re
import subprocess
from pathlib import Path

# A build_deb.sh írja át a csomagba kerülő másolatban; a repóban mindig üres.
_FROZEN_VERSION = ""

# A "git archive" cseréli le a kész szövegre (export-subst); a repóban a minta marad.
_ARCHIVE_DESCRIBE = "$Format:%(describe:tags=true,match=v[0-9]*)$"

_UNKNOWN_VERSION = "0.0.0+ismeretlen"


def _version_from_describe(described: str) -> str:
    """"v0.8.1" -> "0.8.1"; "v0.8.1-5-gabc1234" -> "0.8.1+5.gabc1234"; egyébként üres."""

    match = re.fullmatch(r"v(\d+(?:\.\d+)*)(?:-(\d+)-g([0-9a-f]+))?", described.strip())

    if match is None:
        return ""

    version, ahead, commit = match.groups()
    return f"{version}+{ahead}.g{commit}" if ahead else version


def _git_version() -> str:
    root = Path(__file__).resolve().parent.parent

    if not (root / ".git").exists():
        return ""

    try:
        result = subprocess.run(
            ["git", "-C", str(root), "describe", "--tags", "--match", "v[0-9]*"],
            capture_output=True, text=True, timeout=5, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""

    return _version_from_describe(result.stdout) if result.returncode == 0 else ""


def _detect_version() -> str:
    return (
        _FROZEN_VERSION
        or _git_version()
        or _version_from_describe(_ARCHIVE_DESCRIBE)
        or _UNKNOWN_VERSION
    )


APP_VERSION = _detect_version()

# Az alkalmazás RDNS azonosítója: ez a .desktop fájl, az ikon és a metainfo neve is.
# A csatornától függ (a preview csomagé ...RetroGameLauncher.Preview), lásd apps/channel.py.
from apps.channel import APP_DISPLAY_NAME, APP_ID, CHANNEL, CHANNEL_LABEL  # noqa: E402,F401

BUILD_DEB_YML_VERSION = APP_VERSION
PUBLISH_APT_REPO_YML_VERSION = APP_VERSION

APPSTREAM_RELEASE_VERSION = APP_VERSION
ABOUT_DIALOG_VERSION = APP_VERSION
MAIN_DOC_VERSION = APP_VERSION

CURRENT_STATE = APP_VERSION

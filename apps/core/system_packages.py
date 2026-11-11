"""
Retro Game Launcher - rendszercsomagok ellenőrzése és telepítése terminálban

A telepítés egy látható terminálablakban fut (Konsole, ennek hiányában más),
a sudo-jelszót a felhasználó maga adja meg ott. A launcher nem kezeli a jelszót.
"""

from __future__ import annotations

import shlex
import shutil
import subprocess

from apps.core.logger import get_logger


logger = get_logger(__name__)


def package_installed(package: str) -> bool:
    try:
        result = subprocess.run(
            ["dpkg-query", "-W", "-f=${Status}", package],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False

    return result.returncode == 0 and "install ok installed" in result.stdout


def missing_packages(packages: list[str]) -> list[str]:
    return [package for package in packages if not package_installed(package)]


def _terminal_command(script: str) -> list[str] | None:
    """A telepített terminálemulátor parancssora, ami a végéig vár (nem válik le)."""

    if shutil.which("konsole"):
        return ["konsole", "--nofork", "-e", "bash", "-c", script]

    if shutil.which("gnome-terminal"):
        return ["gnome-terminal", "--wait", "--", "bash", "-c", script]

    if shutil.which("xterm"):
        return ["xterm", "-e", "bash", "-c", script]

    return None


def install_packages_in_terminal(packages: list[str]) -> subprocess.Popen | None:
    """
    Megnyit egy terminált, ahol a `sudo apt install` fut. A visszaadott folyamat
    addig él, amíg a terminál nyitva van; None, ha nincs terminálemulátor.
    """

    names = " ".join(shlex.quote(package) for package in packages)
    script = (
        f"echo 'Telepítés: {names}'; echo; "
        f"sudo apt install -y {names}; "
        "echo; read -rp 'Kész. Nyomj Entert a bezáráshoz...'"
    )

    command = _terminal_command(script)

    if command is None:
        logger.warning("Nem található terminálemulátor a telepítéshez.")
        return None

    return subprocess.Popen(command)

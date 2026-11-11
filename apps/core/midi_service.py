"""
Retro Game Launcher - MIDI-szolgáltatás (FluidSynth) kezelése

Régi játékok MIDI-zenéjéhez kell egy szoftveres szintetizátor, amihez a Wine az
ALSA-szekvencerén át kapcsolódik. A FluidSynth-et háttérben indítjuk, a
beállítások a tesztelt, szaggatásmentes változatot adják (nagyobb puffer, reverb
és chorus kikapcsolva).
"""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from apps.core.game_store import APP_DATA_DIR
from apps.core.logger import get_logger
from apps.core.system_packages import missing_packages


logger = get_logger(__name__)

SOUNDFONT = Path("/usr/share/sounds/sf2/FluidR3_GM.sf2")
PACKAGES = ["fluidsynth", "fluid-soundfont-gm"]
LOG_FILE = APP_DATA_DIR / "fluidsynth.log"

# -z a puffer mérete: 512-nél szaggatott, 1024-nél hibátlan volt (Lenovo LOQ, PipeWire).
AUDIO_BUFFER = 1024


def is_installed() -> bool:
    return not missing_packages(PACKAGES) and SOUNDFONT.is_file()


def is_running() -> bool:
    result = subprocess.run(["pgrep", "-x", "fluidsynth"], capture_output=True)
    return result.returncode == 0


def start() -> bool:
    """Háttérben elindítja a szintetizátort; igaz, ha fut (már futott vagy sikerült)."""

    if is_running():
        return True

    if not is_installed():
        return False

    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)

    with open(LOG_FILE, "w", encoding="utf-8") as log:
        subprocess.Popen(
            [
                "fluidsynth", "-a", "pulseaudio", "-m", "alsa_seq",
                "-r", "44100", "-z", str(AUDIO_BUFFER), "-c", "4",
                "-R", "0", "-C", "0", "-s", "-i", str(SOUNDFONT),
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            start_new_session=True,  # a launcher bezárása ne állítsa le
        )

    for _ in range(20):
        time.sleep(0.2)

        if is_running():
            return True

    return False


def stop() -> bool:
    """
    Leállítja a szintetizátort. A FluidSynth a sima leállító jelzésre (SIGTERM)
    gyakran nem reagál, ezért kényszerítve (SIGKILL) fejezzük be, ha kell.
    """

    for signal_name in ("-TERM", "-KILL"):
        subprocess.run(["pkill", signal_name, "-x", "fluidsynth"], capture_output=True)

        for _ in range(10):
            time.sleep(0.1)

            if not is_running():
                return True

    return not is_running()

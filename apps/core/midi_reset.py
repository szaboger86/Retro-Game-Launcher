"""
Retro Game Launcher - beragadt MIDI-hangok elengedése a játék kilépése után (önálló szkript)

Ha a játék kilépésekor a Wine-t leállítjuk (gamescope-nál "wineserver -k"), vagy a
játék összeomlik, a lenyomva maradt hangjegyek "Note Off" üzenete nem jut el a
FluidSynth-hez. A lecsengő hangmintájú hangkészletnél (FluidR3) ez nem hallatszik,
a kitartott, ismétlődő mintájúnál (pl. TimGM6mb) a hang végtelenül szól (2026-11-20).

Külön folyamatként fut (python3 midi_reset.py --wait-pid <pid>): megvárja, hogy a
játék folyamata kilépjen, majd a FluidSynth ALSA-portjára mind a 16 csatornán
elküldi: kitartó pedál fel (CC64), minden hang ki (CC120, CC123), vezérlők
alaphelyzetbe (CC121). Így a launcher bezárása után is működik. Szándékosan nem
importál semmit az apps csomagból.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time

# (vezérlő, érték): kitartó pedál fel, minden hang azonnal ki, vezérlők alaphelyzetbe,
# minden hangjegy ki.
_CONTROLLERS = ((64, 0), (120, 0), (121, 0), (123, 0))


def fluidsynth_ports() -> list[str]:
    """A FluidSynth ALSA-szekvenszer portjai ("128:0"), az aplaymidi -l listájából."""

    if shutil.which("aplaymidi") is None:
        return []

    try:
        output = subprocess.run(["aplaymidi", "-l"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []

    return [line.split()[0] for line in output.splitlines()[1:] if "FLUID" in line.upper() and line.split()]


def reset_all(ports: list[str] | None = None) -> bool:
    """Elküldi a "minden hang ki" üzeneteket; igaz, ha legalább egy portra sikerült."""

    if shutil.which("aseqsend") is None:
        return False

    data: list[str] = []

    for channel in range(16):
        for controller, value in _CONTROLLERS:
            data += [f"{0xB0 + channel:02X}", f"{controller:02X}", f"{value:02X}"]

    sent = False

    for port in ports if ports is not None else fluidsynth_ports():
        try:
            result = subprocess.run(["aseqsend", "-p", port, *data], capture_output=True, timeout=10)
            sent = sent or result.returncode == 0
        except (OSError, subprocess.SubprocessError):
            continue

    return sent


def wait_for_exit(pid: int) -> None:
    while os.path.exists(f"/proc/{pid}"):
        time.sleep(1)


def main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[1] == "--wait-pid" and argv[2].isdigit():
        wait_for_exit(int(argv[2]))
        # A gamescope / Wine leállása után még kiküldhet pár üzenetet.
        time.sleep(1)

    return 0 if reset_all() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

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


# A Wine saját háttérfolyamatai (ezek indulása nem jelent új programot).
_SYSTEM = {
    "services.exe", "winedevice.exe", "plugplay.exe", "explorer.exe", "svchost.exe",
    "rpcss.exe", "conhost.exe", "winemenubuilder.exe", "start.exe", "tabtip.exe",
    "wineboot.exe", "mscorsvw.exe",
}


def prefix_programs(prefix: str) -> set[str]:
    """A prefixben futó (nem rendszer) Windows-programok "pid:név" alakban."""

    wanted = os.path.realpath(prefix)
    found: set[str] = set()

    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue

        try:
            with open(f"/proc/{entry}/environ", "rb") as handle:
                environ = handle.read().split(b"\0")
            with open(f"/proc/{entry}/cmdline", "rb") as handle:
                first = handle.read().split(b"\0", 1)[0].decode(errors="replace")
        except OSError:
            continue

        value = next((item[11:] for item in environ if item.startswith(b"WINEPREFIX=")), None)

        if value is None or os.path.realpath(value.decode(errors="replace")) != wanted:
            continue

        name = first.replace("\\", "/").rsplit("/", 1)[-1].lower()

        if name.endswith(".exe") and name not in _SYSTEM:
            found.add(f"{entry}:{name}")

    return found


def _alive(pid: int) -> bool:
    """Fut-e még; a kilépett, de a szülője által még el nem takarított (zombi) folyamat nem."""

    try:
        with open(f"/proc/{pid}/stat", "rb") as handle:
            state = handle.read().rsplit(b")", 1)[1].split()[0]
    except (OSError, IndexError):
        return False

    return state != b"Z"


def wait_for_exit(pid: int, prefix: str | None = None) -> None:
    """
    Megvárja a játék kilépését. Ha a prefix meg van adva, közben figyeli, hogy indul-e
    benne új program (pl. a DCCD002 menüjéből egy demó): a menü leállítja a zenéjét,
    de a Wine MCI-lejátszója a leállításkor szóló hangokat nem engedi el (2026-11-20).
    Ilyenkor "minden hang ki".
    """

    known = prefix_programs(prefix) if prefix else set()

    while _alive(pid):
        time.sleep(1)

        if not prefix:
            continue

        current = prefix_programs(prefix)

        if current - known:
            time.sleep(0.5)  # a menü addigra leállítja a saját zenéjét
            reset_all()

        known = current


def main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[1] == "--wait-pid" and argv[2].isdigit():
        prefix = argv[4] if len(argv) >= 5 and argv[3] == "--prefix" else None
        wait_for_exit(int(argv[2]), prefix)
        # A gamescope / Wine leállása után még kiküldhet pár üzenetet.
        time.sleep(1)

    return 0 if reset_all() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

"""
Retro Game Launcher - ki foglalja a hangkimenetet? (Qt-független)

A Monitor-Config azonos nevű moduljának átirata (2026-12-06), két különbséggel:
nem csak a HDMI-kimeneteket nézi, hanem minden hangkártya-kimenetet, és az mpv
is bezárható (játék előtt az is foglalhatja a hangot).

A háttér: ha egy program közvetlenül (ALSA) akar megnyitni egy hangkártya-
kimenetet – pl. az mpv `ao=alsa` módban a HDMI-n lévő Soundbart –, az eszköz
foglalt, amíg a PipeWire-en át bármi más (pl. a játék után futva maradt
FluidSynth, EasyEffects) ugyanoda szól. Ez a modul a `pw-dump` kimenetéből
megkeresi ezeket a programokat, a /proc/asound-ból a közvetlen (ALSA)
megnyitókat, és be is tudja zárni őket.
"""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

from apps.core.logger import get_logger

logger = get_logger(__name__)

# Ezeket sosem ajánljuk fel bezárásra: a hang- és asztali környezet alapfolyamatai
# és a Python-programok (köztük maga a launcher). A /proc/<pid>/comm legfeljebb 15 karakter.
PROTECTED_NAMES = frozenset({
    "pipewire", "pipewire-pulse", "wireplumber", "plasmashell",
    "kwin_wayland", "kwin_x11", "kded6", "systemd", "python", "python3",
})

# Ezeket alapból kijelöljük bezárásra (a többit csak felsoroljuk, a felhasználó dönt).
SUGGESTED_NAMES = frozenset({"fluidsynth"})

# A kimenet akkor tart nyitva hardvereszközt, ha fut, vagy épp csak tétlen
# (a PipeWire a tétlen kimenetet néhány másodperc után függeszti fel).
_ACTIVE_STATES = ("running", "idle")

# Ha az ALSA-eszköz tulajdonosa ezek egyike, a PipeWire tartja nyitva
# (a mögötte lévő programokat a pw-dump kapcsolatai adják meg).
_PIPEWIRE_NAMES = frozenset({"pipewire", "pipewire-pulse", "wireplumber"})


def _pw_dump() -> list | None:
    try:
        result = subprocess.run(["pw-dump"], check=False, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None

    if result.returncode != 0:
        return None

    try:
        return json.loads(result.stdout)
    except ValueError:
        return None


def _as_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _process_name(pid: int) -> str | None:
    try:
        return Path(f"/proc/{pid}/comm").read_text().strip()
    except OSError:
        return None


def _alive(pid: int) -> bool:
    return Path(f"/proc/{pid}").exists()


def _systemd_user_unit(pid: int) -> str | None:
    """A folyamatot futtató user-szintű .service unit neve (pl. "fluidsynth.service")."""

    try:
        lines = Path(f"/proc/{pid}/cgroup").read_text().strip().splitlines()
    except OSError:
        return None

    if not lines:
        return None

    parts = lines[-1].split(":", 2)[-1].strip("/").split("/")

    if not any(p.startswith("user@") and p.endswith(".service") for p in parts):
        return None

    last = parts[-1]

    if last.endswith(".service") and not last.startswith("user@"):
        return last

    return None


def _alsa_device_names() -> dict[tuple[str, str], str]:
    """{(kártya, eszköz): név} az `aplay -l` szerint (HDMI-nél a kijelző / Soundbar neve)."""

    try:
        output = subprocess.run(["aplay", "-l"], check=False, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return {}

    names = {}

    for line in output.splitlines():
        match = re.match(r"^card (\d+): .*?, device (\d+): .*\[([^\]]*)\]$", line)

        if match:
            names[(match.group(1), match.group(2))] = match.group(3)

    return names


def _node_pid(props: dict, clients: dict) -> int | None:
    pid = _as_int(props.get("application.process.id"))

    if pid:
        return pid

    client = clients.get(props.get("client.id"), {}).get("info", {}).get("props", {})
    return _as_int(client.get("application.process.id")) or _as_int(client.get("pipewire.sec.pid"))


def _new_holder(pid: int | None, name: str, own_pid: int, comm: str | None) -> dict:
    return {
        "pid": pid,
        "name": name,
        "outputs": [],
        "unit": _systemd_user_unit(pid) if pid else None,
        "protected": (not pid) or pid == own_pid or comm in PROTECTED_NAMES,
        "suggested": comm in SUGGESTED_NAMES,
        "direct": False,
    }


def _add_direct_alsa_holders(holders: dict, device_names: dict, own_pid: int) -> None:
    """Akik a kimenetet a PipeWire megkerülésével, közvetlenül (ALSA) tartják nyitva
    (pl. az mpv ao=alsa módban). Ezek a /proc/asound-ból derülnek ki."""

    for status in Path("/proc/asound").glob("card*/pcm*p/sub*/status"):
        try:
            owner = re.search(r"owner_pid\s*:\s*(\d+)", status.read_text())
            info = (status.parent.parent / "info").read_text()
        except OSError:
            continue

        if not owner:
            continue

        pid = int(owner.group(1))
        comm = _process_name(pid)

        if comm in _PIPEWIRE_NAMES:
            continue

        card = re.search(r"^card:\s*(\d+)", info, flags=re.MULTILINE)
        device = re.search(r"^device:\s*(\d+)", info, flags=re.MULTILINE)
        pcm_id = re.search(r"^id:\s*(.+)$", info, flags=re.MULTILINE)
        label = (
            (device_names.get((card.group(1), device.group(1))) if card and device else None)
            or (pcm_id.group(1) if pcm_id else "hangkártya")
        )

        holder = holders.setdefault(pid, _new_holder(pid, comm or "ismeretlen", own_pid, comm))
        holder["direct"] = True

        if label not in holder["outputs"]:
            holder["outputs"].append(label)


def find_output_holders() -> list[dict] | None:
    """
    A hangkártya-kimeneteket használó programok:
    [{pid, name, outputs, unit, protected, suggested, direct}, ...].
    None, ha a pw-dump nem futott le (nem ellenőrizhető).
    """

    dump = _pw_dump()

    if dump is None:
        logger.warning("A 'pw-dump' nem futott le, a hangkimenet foglaltsága nem ellenőrizhető.")
        return None

    nodes = {o["id"]: o for o in dump if o.get("type") == "PipeWire:Interface:Node"}
    clients = {o["id"]: o for o in dump if o.get("type") == "PipeWire:Interface:Client"}
    links = [o for o in dump if o.get("type") == "PipeWire:Interface:Link"]
    device_names = _alsa_device_names()
    own_pid = os.getpid()
    holders: dict = {}

    for sink_id, sink in nodes.items():
        info = sink.get("info", {})
        props = info.get("props", {})

        # Csak a valódi hangkártya-kimenetek (a virtuálisak, pl. easyeffects_sink, nem)
        if props.get("media.class") != "Audio/Sink" or not str(props.get("node.name", "")).startswith("alsa_output"):
            continue

        if info.get("state") not in _ACTIVE_STATES:
            continue

        key = (str(props.get("alsa.card")), str(props.get("alsa.device")))
        label = device_names.get(key) or props.get("node.description") or props.get("node.name")

        for link in links:
            link_info = link.get("info", {})

            if link_info.get("input-node-id") != sink_id:
                continue

            upstream = nodes.get(link_info.get("output-node-id"))

            if upstream is None:
                continue

            up_props = upstream.get("info", {}).get("props", {})
            pid = _node_pid(up_props, clients)
            comm = _process_name(pid) if pid else None
            name = (
                up_props.get("application.name") or comm
                or up_props.get("node.description") or up_props.get("node.name") or "ismeretlen"
            )
            holder = holders.setdefault(pid if pid else name, _new_holder(pid, name, own_pid, comm))

            if label not in holder["outputs"]:
                holder["outputs"].append(label)

    _add_direct_alsa_holders(holders, device_names, own_pid)

    result = list(holders.values())
    logger.info("Hangkimenet-foglalók: %s", [(h["name"], h["pid"]) for h in result])
    return result


def close_holder(holder: dict, timeout: float = 3.0) -> tuple[bool, str]:
    """
    Bezárja a foglaló programot. Ha systemd user-service, előbb azt állítja le (így nem
    indul újra); egyébként SIGTERM. A FluidSynth a SIGTERM-re gyakran nem reagál,
    ezért nála – és csak nála – a határidő után SIGKILL jön.
    Visszatér: (sikerült, üzenet).
    """

    pid = holder.get("pid")
    name = holder.get("name", "?")

    if holder.get("protected") or not pid:
        return False, f"{name}: ezt a folyamatot innen nem zárjuk be."

    unit = holder.get("unit")

    if unit:
        try:
            subprocess.run(["systemctl", "--user", "stop", unit], check=False, capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError) as error:
            logger.warning("%s leállítása nem sikerült, SIGTERM jön: %s", unit, error)

    signals = [signal.SIGTERM]

    if _process_name(pid) == "fluidsynth":
        signals.append(signal.SIGKILL)

    for sig in signals:
        if _alive(pid):
            try:
                os.kill(pid, sig)
            except ProcessLookupError:
                pass
            except PermissionError as error:
                return False, f"{name} (pid {pid}): nincs jogosultság a bezáráshoz ({error})."

        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            if not _alive(pid):
                logger.info("%s (pid %s) bezárva.", name, pid)
                return True, f"{name} bezárva."
            time.sleep(0.1)

    return False, f"{name} (pid {pid}) {timeout:.0f} mp alatt sem állt le. Zárd be kézzel, vagy próbáld újra."

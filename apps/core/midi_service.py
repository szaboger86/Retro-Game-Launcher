"""
Retro Game Launcher - MIDI-szolgáltatás (FluidSynth) kezelése

Régi játékok MIDI-zenéjéhez kell egy szoftveres szintetizátor, amihez a Wine az
ALSA-szekvencerén át kapcsolódik. A FluidSynth-et háttérben indítjuk, a
beállítások a tesztelt, szaggatásmentes változatot adják (nagyobb puffer, reverb
és chorus kikapcsolva).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from apps.core.game_store import APP_DATA_DIR
from apps.core.logger import get_logger
from apps.core.system_packages import missing_packages


logger = get_logger(__name__)

SOUNDFONT = Path("/usr/share/sounds/sf2/FluidR3_GM.sf2")
PACKAGES = ["fluidsynth", "fluid-soundfont-gm"]
# Az alsa-utils aseqsend / aplaymidi parancsa küldi a "minden hang ki" jelzést
# (apps/core/midi_reset.py): nélküle a beragadt hangok nem szűnnek meg. A FluidSynth
# enélkül is szól, ezért az is_installed() nem követeli meg, de a telepítés felteszi.
TOOLS_PACKAGE = "alsa-utils"
TOOLS_BINARIES = ("aseqsend", "aplaymidi")
LOG_FILE = APP_DATA_DIR / "fluidsynth.log"

# -z a puffer mérete: 512-nél szaggatott, 1024-nél hibátlan volt (Lenovo LOQ, PipeWire).
AUDIO_BUFFER = 1024

# -g a hangerő (erősítés). A FluidSynth alapértéke 0.2, amivel a régi játékok MIDI-zenéje
# alig hallható (2026-11-20, DCCD002); 1.0 körül még nem torzít.
DEFAULT_GAIN = 1.0
MIN_GAIN = 0.1
MAX_GAIN = 2.0


def format_gain(gain: float) -> str:
    return f"{gain:.1f}"


def configured_gain() -> float:
    """A Beállításokban választott MIDI-hangerő."""

    from apps.core.app_settings import load_settings

    try:
        gain = float(load_settings().get("midi_gain", DEFAULT_GAIN))
    except (TypeError, ValueError):
        gain = DEFAULT_GAIN

    return min(MAX_GAIN, max(MIN_GAIN, gain))


# A Debian fluidsynth csomagja felhasználói szolgáltatást is hoz (fluidsynth.service),
# ami bejelentkezéskor indul. Az alapbeállítása (/etc/default/fluidsynth) nem ad meg
# hangkimenetet, ezért az ALSA "default"-ot nyitná, amit a PipeWire foglal: a
# FluidSynth "Failed to create the audio driver" után hang nélkül fut tovább, a Wine
# MIDI-je megérkezik, de nem szól (2026-11-19, DCCD002). A felhasználói beállítás
# (~/.config/fluidsynth) felülírja, a drop-in pedig a PipeWire után indítja.
SERVICE = "fluidsynth.service"
CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
USER_CONFIG = CONFIG_HOME / "fluidsynth"
SERVICE_DROPIN = CONFIG_HOME / "systemd" / "user" / f"{SERVICE}.d" / "retro-game-launcher.conf"

STATUS_OK = "ok"            # fut, és van hangkimenete
STATUS_SILENT = "silent"    # fut, de nincs hangkimenete (nem szól)
STATUS_STOPPED = "stopped"  # nem fut
STATUS_UNKNOWN = "unknown"  # fut, de a hangkimenet nem ellenőrizhető (nincs pactl)

def _user_config_text(gain: float) -> str:
    return f"""# FluidSynth felhasználói beállítás (a /etc/default/fluidsynth felülírása),
# a Retro Game Launcher írta. A Debian alapbeállítása hangkimenet nélkül indul
# (ALSA "default"), azt a PipeWire foglalja, ezért nem szól. Ezek a launcher
# tesztelt értékei: PulseAudio/PipeWire kimenet, ALSA-szekvenszer bemenet
# (Wine MIDI), {AUDIO_BUFFER}-es puffer (512-nél szaggatott), reverb és chorus kikapcsolva,
# hangerő (-g) a Beállítások > Hang > MIDI szerint.
OTHER_OPTS='-a pulseaudio -m alsa_seq -r 48000 -z {AUDIO_BUFFER} -c 4 -R 0 -C 0 -g {format_gain(gain)}'
"""

_DROPIN_TEXT = """# A Retro Game Launcher írta: a FluidSynth csak a PipeWire hangszervere után
# induljon, különben bejelentkezéskor nem találja a hangkimenetet.
[Unit]
After=pipewire-pulse.service wireplumber.service
Wants=pipewire-pulse.service wireplumber.service

[Service]
ExecStartPre=/bin/sleep 3
"""


def is_installed() -> bool:
    return not missing_packages(PACKAGES) and SOUNDFONT.is_file()


def tools_installed() -> bool:
    """Megvannak-e a beragadt hangok elengedéséhez kellő parancsok (alsa-utils)."""

    return all(shutil.which(binary) for binary in TOOLS_BINARIES)


def packages_to_install() -> list[str]:
    """A MIDI-hez hiányzó csomagok (a FluidSynth, a hangkészlet és az alsa-utils)."""

    missing = missing_packages(PACKAGES)

    if not tools_installed():
        missing.append(TOOLS_PACKAGE)

    return missing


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
                "-R", "0", "-C", "0", "-g", format_gain(configured_gain()),
                "-s", "-i", *(str(path) for path in soundfont_files(configured_soundfont())),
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


def ensure_running_for_game() -> bool:
    """Játék indítása előtt: ha telepítve van, de nem fut, elindítja (a launcher saját
    példányát). Igaz, ha fut."""

    if is_running():
        return True

    if not is_installed():
        return False

    started = start()
    logger.info("MIDI játékhoz indítva: %s", "sikerült" if started else "NEM sikerült")
    return started


def autostart_enabled() -> bool:
    """Igaz, ha a rendszer FluidSynth-szolgáltatása bejelentkezéskor magától elindul."""

    result = _systemctl("is-enabled", SERVICE)
    return result is not None and result.stdout.strip() == "enabled"


def service_masked() -> bool:
    """Igaz, ha a szolgáltatás a felhasználónál le van tiltva (mask; lásd set_autostart)."""

    result = _systemctl("is-enabled", SERVICE)
    return result is not None and result.stdout.strip().startswith("masked")


def set_autostart(enabled: bool) -> bool:
    """
    A szolgáltatás bejelentkezéskori indulásának be- / kikapcsolása (a futó példányt
    nem érinti). Igaz, ha a kért állapot érvényes lett.

    A Debian-csomag a szolgáltatást globálisan kapcsolja be
    (/etc/systemd/user/default.target.wants): ilyenkor a `systemctl --user disable`
    sikerrel (0) tér vissza, de nem csinál semmit, a szolgáltatás bejelentkezéskor
    továbbra is elindul (2026-12-17). Ezért ha a disable után még be van kapcsolva,
    felhasználói szinten letiltjuk (mask: ~/.config/systemd/user/fluidsynth.service
    -> /dev/null). A launcher saját példánya (start()) ettől függetlenül indul.
    """

    if enabled:
        _systemctl("unmask", SERVICE)

        if not autostart_enabled():
            _systemctl("enable", SERVICE)
    else:
        _systemctl("disable", SERVICE)

        if autostart_enabled():
            _systemctl("mask", SERVICE)

    ok = autostart_enabled() == enabled

    if ok:
        logger.info("FluidSynth automatikus indulása bejelentkezéskor: %s", "be" if enabled else "ki")
    else:
        logger.warning("A FluidSynth automatikus indulásának módosítása nem sikerült (is-enabled: %s)",
                       _is_enabled_text())

    return ok


def _is_enabled_text() -> str:
    result = _systemctl("is-enabled", SERVICE)
    return result.stdout.strip() if result is not None else "nincs systemctl"


def enforce_play_only_autostart() -> None:
    """
    „MIDI csak játék közben”: a rendszer szolgáltatása ne induljon el bejelentkezéskor,
    mert az első játék végéig foglalná a hangkimenetet. A launcher indulásakor fut.
    """

    from apps.core.app_settings import load_settings

    if not bool(load_settings().get("midi_only_while_playing", True)):
        return

    if is_installed() and autostart_enabled():
        logger.info("„MIDI csak játék közben”: a bejelentkezéskori indulás kikapcsolása")
        set_autostart(False)


def _restart_service_unit() -> None:
    """
    A szolgáltatás újraindítása. Letiltott (mask) szolgáltatás nem indítható újra:
    ilyenkor leállítjuk, és a launcher saját példánya indul helyette.
    """

    if service_masked():
        stop()

        if not start():
            raise RuntimeError(f"A FluidSynth nem indult újra. Részletek: {LOG_FILE}")
        return

    result = _systemctl("restart", SERVICE)

    if result is None or result.returncode != 0:
        detail = (result.stderr.strip() if result is not None else "") or "systemctl nem érhető el"
        raise RuntimeError(f"A FluidSynth-szolgáltatás újraindítása nem sikerült: {detail}")


def stop() -> bool:
    """
    Leállítja a szintetizátort. A FluidSynth a sima leállító jelzésre (SIGTERM)
    gyakran nem reagál, ezért kényszerítve (SIGKILL) fejezzük be, ha kell.
    Ha a rendszer szolgáltatásaként fut, előbb azt állítjuk le (systemctl), hogy
    rendben, „leállítva” állapotba kerüljön.
    """

    if service_active():
        _systemctl("stop", SERVICE)

    for signal_name in ("-TERM", "-KILL"):
        subprocess.run(["pkill", signal_name, "-x", "fluidsynth"], capture_output=True)

        for _ in range(10):
            time.sleep(0.1)

            if not is_running():
                return True

    return not is_running()


def _has_audio_stream() -> bool | None:
    """Van-e a FluidSynth-nek hangfolyama a PipeWire/PulseAudio-ban; None, ha nem ellenőrizhető."""

    if shutil.which("pactl") is None:
        return None

    try:
        result = subprocess.run(
            ["pactl", "-f", "json", "list", "sink-inputs"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        streams = json.loads(result.stdout or "[]") if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None

    if streams is None:
        return None

    for stream in streams:
        properties = stream.get("properties") or {}

        if (
            properties.get("application.process.binary") == "fluidsynth"
            or str(properties.get("application.name", "")).lower() == "fluidsynth"
        ):
            return True

    return False


def audio_status() -> str:
    """A szintetizátor állapota: STATUS_OK / STATUS_SILENT / STATUS_STOPPED / STATUS_UNKNOWN."""

    if not is_running():
        return STATUS_STOPPED

    stream = _has_audio_stream()

    if stream is None:
        return STATUS_UNKNOWN

    return STATUS_OK if stream else STATUS_SILENT


def _systemctl(*args: str) -> subprocess.CompletedProcess | None:
    if shutil.which("systemctl") is None:
        return None

    try:
        return subprocess.run(
            ["systemctl", "--user", *args], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return None


def service_active() -> bool:
    """Igaz, ha a rendszer (Debian-csomag) felhasználói FluidSynth-szolgáltatása fut."""

    result = _systemctl("is-active", SERVICE)
    return result is not None and result.stdout.strip() == "active"


def _has_ordering_dropin() -> bool:
    """Van-e már (pl. kézzel írt) drop-in, ami a PipeWire után indítja a szolgáltatást."""

    for path in SERVICE_DROPIN.parent.glob("*.conf"):
        try:
            if "pipewire-pulse" in path.read_text(encoding="utf-8", errors="replace"):
                return True
        except OSError:
            continue

    return False


def _wait_for_audio(seconds: float) -> bool:
    deadline = time.monotonic() + seconds

    while time.monotonic() < deadline:
        if audio_status() == STATUS_OK:
            return True

        time.sleep(0.5)

    return audio_status() == STATUS_OK


def repair() -> str:
    """
    Hang nélkül futó FluidSynth javítása. A rendszer szolgáltatásánál felhasználói
    beállítást és indítási sorrendet ír (a meglévő ~/.config/fluidsynth-et
    .bak néven megőrzi), majd újraindítja; különben leállítja, és a launcher saját,
    PulseAudio-kimenetes példányát indítja. Visszaadja az eredmény leírását;
    hiba esetén RuntimeError.
    """

    if service_active() and not service_masked():
        CONFIG_HOME.mkdir(parents=True, exist_ok=True)

        text = _user_config_text(configured_gain())

        if USER_CONFIG.is_file() and USER_CONFIG.read_text(encoding="utf-8", errors="replace") != text:
            backup = USER_CONFIG.with_name(USER_CONFIG.name + ".bak")
            shutil.copy2(USER_CONFIG, backup)
            logger.info("A korábbi FluidSynth-beállítás mentve: %s", backup)

        USER_CONFIG.write_text(text, encoding="utf-8")
        if not _has_ordering_dropin():
            SERVICE_DROPIN.parent.mkdir(parents=True, exist_ok=True)
            SERVICE_DROPIN.write_text(_DROPIN_TEXT, encoding="utf-8")

        _systemctl("daemon-reload")
        result = _systemctl("restart", SERVICE)

        if result is None or result.returncode != 0:
            detail = (result.stderr.strip() if result is not None else "") or "systemctl nem érhető el"
            raise RuntimeError(f"A FluidSynth-szolgáltatás újraindítása nem sikerült: {detail}")

        if not _wait_for_audio(12):
            raise RuntimeError(
                "A FluidSynth-szolgáltatás újraindult, de még mindig nincs hangkimenete. "
                "Részletek: journalctl --user -u fluidsynth -b"
            )

        logger.info("A FluidSynth-szolgáltatás javítva (%s)", USER_CONFIG)
        return (
            f"A FluidSynth-szolgáltatás beállítása javítva ({USER_CONFIG}), "
            "újraindítva, most már szól."
        )

    stop()

    if not start() or not _wait_for_audio(8):
        raise RuntimeError(f"A FluidSynth hangkimenettel nem indult el. Részletek: {LOG_FILE}")

    return "A FluidSynth újraindult hangkimenettel, most már szól."


_GAIN_OPTION = re.compile(r"(?<!\S)-g\s+[0-9.]+")


def _with_gain(config_text: str, gain: float) -> str:
    """Az OTHER_OPTS sorban beállítja (vagy hozzáadja) a -g értéket, a többit nem bántja."""

    lines = config_text.splitlines()
    value = f"-g {format_gain(gain)}"

    for index, line in enumerate(lines):
        stripped = line.strip()

        if not stripped.startswith("OTHER_OPTS="):
            continue

        key, _, options = line.partition("=")
        quote = options[:1] if options[:1] in ("'", '"') else ""
        inner = options[1:-1] if quote and options.endswith(quote) else options

        if _GAIN_OPTION.search(inner):
            inner = _GAIN_OPTION.sub(value, inner)
        else:
            inner = f"{inner} {value}".strip()

        lines[index] = f"{key}={quote}{inner}{quote}"
        return "\n".join(lines) + "\n"

    return "\n".join([*lines, f"OTHER_OPTS='{value}'"]) + "\n"


# A FluidSynth saját alapértéke, ha nincs -g kapcsoló.
FLUIDSYNTH_DEFAULT_GAIN = 0.2


def active_gain() -> float:
    """
    A ténylegesen érvényes hangerő: a rendszer szolgáltatásánál a ~/.config/fluidsynth
    -g értéke (ha nincs, a FluidSynth alapértéke, 0.2), különben a launcher beállítása.
    """

    if service_active() or USER_CONFIG.is_file():
        try:
            text = USER_CONFIG.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return FLUIDSYNTH_DEFAULT_GAIN

        for line in text.splitlines():
            if line.strip().startswith("OTHER_OPTS="):
                match = _GAIN_OPTION.search(line)

                if match:
                    try:
                        return float(match.group(0).split()[-1])
                    except ValueError:
                        break

        return FLUIDSYNTH_DEFAULT_GAIN

    return configured_gain()


# A hangkészletek (SoundFont) szokásos helyei: a Debian-csomagoké és a felhasználóé.
SOUNDFONT_DIRS = (
    Path("/usr/share/sounds/sf2"),
    Path("/usr/share/sounds/sf3"),
    Path("/usr/share/soundfonts"),
    Path.home() / ".local" / "share" / "soundfonts",
)
# A .dls a Windows "Microsoft GS Wavetable SW Synth" hangkészletének formátuma (gm.dls):
# a Debian FluidSynth-je (libinstpatch-csel) közvetlenül betölti (2026-11-20).
SOUNDFONT_SUFFIXES = {".sf2", ".sf3", ".dls"}

# Kiegészítő hangkészletek: önmagukban nincs bennük alap hangszer (a FluidSynth
# "No preset found"-ot ír, és nem szól), az alapkészlettel együtt kell betölteni.
# A Debian fluid-soundfont-gs csomagja csak a GS-bővítés (3 MB) a FluidR3_GM-hez.
ADDON_SOUNDFONTS = {"fluidr3_gs": "FluidR3_GM"}


def is_addon_soundfont(path: Path) -> bool:
    """Kiegészítő (önmagában nem szóló) hangkészlet-e; a Beállításokban nem választható."""

    return path.stem.lower() in ADDON_SOUNDFONTS


def addon_base(path: Path) -> Path | None:
    """A kiegészítő hangkészlet alapkészlete (ugyanabban a mappában), ha van."""

    base = ADDON_SOUNDFONTS.get(path.stem.lower())

    if base is None:
        return None

    for suffix in (".sf2", ".sf3"):
        candidate = path.with_name(base + suffix)

        if candidate.is_file():
            return candidate

    return None


def soundfont_files(path: Path) -> list[Path]:
    """
    A betöltendő fájlok sorrendben: kiegészítőnél előbb az alapkészlet. A FluidSynth-ben
    a később betöltött készlet élvez elsőbbséget, így a kiegészítő hangszerei szólnak.
    """

    base = addon_base(path)
    return [base, path] if base is not None else [path]


def available_soundfonts() -> list[Path]:
    """A telepített hangkészletek (a hivatkozások, pl. default-GM, egyszer szerepelnek)."""

    found: dict[str, Path] = {}

    for folder in SOUNDFONT_DIRS:
        try:
            entries = sorted(folder.iterdir(), key=lambda path: path.name.lower())
        except OSError:
            continue

        for path in entries:
            if path.suffix.lower() in SOUNDFONT_SUFFIXES and path.is_file():
                found.setdefault(os.path.realpath(path), Path(os.path.realpath(path)))

    return list(found.values())


def configured_soundfont() -> Path:
    """A Beállításokban választott hangkészlet (ha nincs vagy eltűnt, az alapértelmezett)."""

    from apps.core.app_settings import load_settings

    chosen = str(load_settings().get("midi_soundfont") or "").strip()

    if chosen and Path(chosen).is_file():
        return Path(chosen)

    return SOUNDFONT


def active_soundfont() -> Path | None:
    """A futó FluidSynth hangkészlete (a parancssorából), vagy None, ha nem fut."""

    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue

        try:
            args = (proc / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue

        if not args or Path(args[0].decode(errors="replace")).name != "fluidsynth":
            continue

        for arg in reversed(args):
            text = arg.decode(errors="replace")

            if Path(text).suffix.lower() in SOUNDFONT_SUFFIXES:
                return Path(os.path.realpath(text))

        return None

    return None


def _with_option(config_text: str, key: str, value: str) -> str:
    """A KEY=... sort lecseréli (vagy hozzáadja), a fájl többi részét nem bántja."""

    lines = config_text.splitlines()

    for index, line in enumerate(lines):
        if line.strip().startswith(f"{key}="):
            lines[index] = f"{key}={value}"
            return "\n".join(lines) + "\n"

    return "\n".join([*lines, f"{key}={value}"]) + "\n"


def _service_safe_path(path: Path) -> Path:
    """
    A Debian-szolgáltatás a SOUND_FONT-ot idézőjelek nélkül adja át ($SOUND_FONT),
    így a szóközös útvonal szétesne: ilyenkor szóköz nélküli hivatkozást készít.
    """

    if not any(char.isspace() for char in str(path)):
        return path

    folder = Path.home() / ".local" / "share" / "soundfonts"
    folder.mkdir(parents=True, exist_ok=True)
    link = folder / re.sub(r"\s+", "_", path.name)

    if link.is_symlink() or link.exists():
        if link.is_symlink() and os.path.realpath(link) == os.path.realpath(path):
            return link

        link = folder / re.sub(r"\s+", "_", f"{path.stem}-{abs(hash(str(path))) % 10000}{path.suffix}")
        link.unlink(missing_ok=True)

    link.symlink_to(path)
    return link


def apply_settings(gain: float | None = None, soundfont: str | Path | None = None) -> None:
    """
    A MIDI-hangerő és/vagy a hangkészlet érvényesítése (a Beállítások OK gombjára),
    egyetlen újraindítással. A rendszer szolgáltatásánál a ~/.config/fluidsynth
    -g és SOUND_FONT értékét írja át, és újraindítja; a launcher saját példányát
    az új értékekkel indítja újra (azokat a Beállítások már elmentette).
    Hiba esetén RuntimeError.
    """

    if gain is not None:
        gain = min(MAX_GAIN, max(MIN_GAIN, float(gain)))

    uses_service = service_active() or USER_CONFIG.is_file()

    if uses_service:
        if USER_CONFIG.is_file():
            text = USER_CONFIG.read_text(encoding="utf-8", errors="replace")
        else:
            text = _user_config_text(gain if gain is not None else DEFAULT_GAIN)

        if gain is not None:
            text = _with_gain(text, gain)

        if soundfont is not None:
            # Több fájl (kiegészítő + alapkészlet) szóközzel; a szolgáltatás $SOUND_FONT-ja
            # szavakra bontja, ezért a fájlnevekben nem lehet szóköz (_service_safe_path).
            files = [str(_service_safe_path(path)) for path in soundfont_files(Path(soundfont))]
            value = files[0] if len(files) == 1 else '"' + " ".join(files) + '"'
            text = _with_option(text, "SOUND_FONT", value)

        CONFIG_HOME.mkdir(parents=True, exist_ok=True)
        USER_CONFIG.write_text(text, encoding="utf-8")
        changes = [
            *([f"hangerő -g {format_gain(gain)}"] if gain is not None else []),
            *([f"hangkészlet: {soundfont}"] if soundfont is not None else []),
        ]
        logger.info("MIDI-beállítás: %s (%s)", ", ".join(changes), USER_CONFIG)

        if service_active():
            _restart_service_unit()

        return

    if is_running():
        stop()

        if not start():
            raise RuntimeError(f"A FluidSynth nem indult újra. Részletek: {LOG_FILE}")

    logger.info("MIDI-beállítás alkalmazva (a launcher saját FluidSynth-e)")


def apply_gain(gain: float) -> None:
    apply_settings(gain=gain)


def restart() -> None:
    """
    A MIDI-szintetizátor újraindítása (Beállítások > Hang): a rendszer szolgáltatását
    systemctl-lel, a launcher saját példányát leállítással és indítással. Hiba esetén
    RuntimeError.
    """

    if service_active():
        _restart_service_unit()
        logger.info("A FluidSynth-szolgáltatás újraindítva.")
        return

    stop()

    if not start():
        raise RuntimeError(f"A FluidSynth nem indult újra. Részletek: {LOG_FILE}")

    logger.info("A FluidSynth újraindítva (a launcher saját példánya).")


def silence() -> bool:
    """Beragadt hangok elhallgattatása ("minden hang ki" mind a 16 csatornán)."""

    from apps.core import midi_reset

    return midi_reset.reset_all()

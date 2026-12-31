"""
Retro Game Launcher - Wine alapbeállítások Windows-os játékokhoz

Ez a modul felelős azért, hogy amikor felveszel egy Windows-os (.exe)
játékot, a Wine automatikusan be legyen állítva hozzá - nem kell
kézzel babrálni a Wine beállításait minden egyes játéknál.
"""

import os
import shlex
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable

from apps.core.game_store import APP_DATA_DIR, is_demo
from apps.core.logger import get_logger
from apps.core.wine_profiles import DEFAULT_PROFILE_ID as DEFAULT_PROFILE


logger = get_logger(__name__)


class WineSetupError(RuntimeError):
    """
    A Wine-prefix nem jött létre (nincs Wine, hiányzik a 32 bites része, a wineboot hibával
    állt le). Ilyenkor nincs értelme folytatni: a telepítő vagy a játék sem indulna el.
    """


# --- Ide írhatod át az alapértelmezett beállításokat, ha mást szeretnél: ---

DEFAULT_WINDOWS_VERSION = "win7"    # milyen Windows-verziót szimuláljon a Wine
DEFAULT_RESOLUTION = "1024x768"     # ablakos felbontás (szélesség x magasság)

WINE_PREFIXES_DIR = APP_DATA_DIR / "wineprefixes"

# Játékonként választható Wine-verziók (pl. Kron4ek buildek) mappája; a
# tools/crysis-wine-teszt.sh szkript is ide tölti le a Wine-t.
WINE_RUNNERS_DIR = Path.home() / "Games" / "runners"


def default_wine_settings() -> dict:
    return {
        "windows_version": DEFAULT_WINDOWS_VERSION,
        "resolution": DEFAULT_RESOLUTION,
    }


# A játék rögzített mappaneve a games.json-ban (csak átnevezett játéknál).
FOLDER_KEY = "folder_name"

# A prefix-mappa neve, ha a Beállítások > Wine oldalon átnevezték (Wine-prefixek átnevezése).
# Csak a prefix mappáját érinti: a játék többi mappája (ISO-felcsatolás, naplók, mentett
# beállítások) továbbra is a game_slug() szerint jár.
PREFIX_KEY = "prefix_name"


def _slugify(name: str) -> str:
    cleaned = "".join(
        char if char.isalnum() else "-"
        for char in str(name).strip().lower()
    ).strip("-")

    return cleaned or "game"


def game_slug(game: dict) -> str:
    """
    A játék mappaneve (Wine-prefix, ISO-felcsatolás, mentett beállítások).
    A demó "-demo" utótagot kap, hogy a teljes verzióval ne osztozzanak.

    Átnevezett játéknál a FOLDER_KEY őrzi a korábbi mappanevet (keep_folder_on_rename).
    """

    pinned = str(game.get(FOLDER_KEY, "") or "").strip()

    if pinned:
        return _slugify(pinned)

    slug = _slugify(game.get("name", "game"))
    return f"{slug}-demo" if is_demo(game) else slug


def keep_folder_on_rename(old_game: dict, new_game: dict) -> None:
    """
    Átnevezéskor (vagy a demó jelölés váltásakor) a Wine-os játék a meglévő prefixét
    tartja meg: a mappát nem mozgatjuk, így a benne lévő útvonalak sem törnek el.
    """

    if new_game.get("type") != "wine" or not wine_prefix_path(old_game).is_dir():
        return

    folder = game_slug(old_game)
    new_game.pop(FOLDER_KEY, None)

    if game_slug(new_game) != folder:
        new_game[FOLDER_KEY] = folder


def wine_prefix_path(game: dict) -> Path:
    renamed = str(game.get(PREFIX_KEY, "") or "").strip()
    return WINE_PREFIXES_DIR / (renamed or game_slug(game))


def uses_umu(game: dict) -> bool:
    """
    Igaz, ha a játék umu-val (UMU-Proton) fut, nem a Wine-nal (apps/core/umu.py).

    - A profil / játék "umu" kulcsa: False = mindig Wine (kivétel), True = mindig umu.
    - Meglévő prefixnél az számít, mi hozta létre: a Wine-nal készült prefix Wine-nal
      fut tovább (a Proton átalakítaná), a Proton-prefix umu-val.
    - Új prefixnél: Wine. A umu opcionális, csak a "umu": True kéri (2026-12-16: a
      játékok többsége régi, DirectDraw-os / 32 bites, ezeknél a Proton nem segít,
      a Crysis pedig vele nem is indult, docs/UMU_TAPASZTALATOK.md).
    """

    from apps.core import umu

    choice = (game.get("wine_settings") or {}).get("umu")

    if choice is False:
        return False

    prefix = wine_prefix_path(game)

    if (prefix / "system.reg").exists():
        return umu.is_proton_prefix(prefix) or choice is True

    return choice is True


def wine_launcher(game: dict) -> list[str]:
    """
    A Windows-programok indítója a játék prefixében: ["wine"] vagy ["umu-run"].
    Utána jön a program és az argumentumai (pl. "winecfg", "reg add ...", "explorer").
    """

    if uses_umu(game):
        from apps.core import umu

        return [umu.umu_binary() or "umu-run"]

    return ["wine"]


def umu_env(game: dict) -> dict:
    """A umu-run saját változói: GAMEID (a protonfixes ez alapján javít), STORE, PROTONPATH."""

    from apps.core import umu

    settings = game.get("wine_settings") or {}
    game_id = str(settings.get("umu_game_id") or "").strip() or umu.lookup_game_id(
        str(game.get("name", "")), game.get("executable_path")
    )
    env = {"GAMEID": game_id, "STORE": "none"}

    # Rögzített Proton (kivétel); nélküle a umu a legfrissebb UMU-Protont használja és frissíti.
    pinned = str(settings.get("umu_proton") or "").strip()

    if pinned:
        found = umu.proton_dir(pinned)
        env["PROTONPATH"] = str(found) if found else pinned

    return env


def _any_installed_runner_bin() -> Path | None:
    """Az első letöltött Wine bin mappája a WINE_RUNNERS_DIR alatt (név szerint rendezve)."""

    try:
        runners = sorted(path for path in WINE_RUNNERS_DIR.iterdir() if path.is_dir())
    except OSError:
        return None

    for runner in runners:
        for sub in ("bin", "files/bin"):
            if (runner / sub / "wine").is_file():
                logger.info("Nincs rendszer-Wine, a letöltött Wine-t használom: %s", runner)
                return runner / sub

    return None


def wine_runner_bin(settings: dict) -> Path | None:
    """
    A profil "wine_runner" kulcsa által megadott Wine bin mappája, ha létezik.

    Érték: mappanév a WINE_RUNNERS_DIR alatt (pl. "wine-10.8-staging-amd64") vagy
    abszolút útvonal. Ha a Wine nincs meg, None (a rendszer Wine-ja marad).

    Ha a profil nem ad meg Wine-t, és a rendszeren sincs, egy már letöltött
    Wine-verziót használ (ha van ilyen), hogy a játék ne álljon le "nincs Wine" hibával.
    """

    name = settings.get("wine_runner")

    if not name:
        return None if shutil.which("wine") else _any_installed_runner_bin()

    runner = Path(str(name)).expanduser()

    if not runner.is_absolute():
        runner = WINE_RUNNERS_DIR / runner

    for sub in ("bin", "files/bin"):  # a Proton-buildeknél a files/bin alatt van
        if (runner / sub / "wine").is_file():
            return runner / sub

    logger.warning("A profilban megadott Wine nem található, a rendszer Wine-ja marad: %s", runner)
    return None


def _has_nvidia_gpu() -> bool:
    """Igaz, ha van betöltött NVIDIA-driver, ami valódi GPU-t lát."""

    try:
        return any(Path("/proc/driver/nvidia/gpus").iterdir())
    except OSError:
        return False


def wine_extra_env(game: dict) -> dict:
    """A profilban megadott extra környezeti változók (sync, PRIME, egyéni)."""

    settings = game.get("wine_settings") or {}
    extra: dict[str, str] = {}
    umu_mode = uses_umu(game)

    if settings.get("disable_sync"):
        extra["WINEESYNC"] = "0"
        extra["WINEFSYNC"] = "0"

        # A Proton a saját kapcsolóit nézi, a WINEESYNC-et felülírja.
        if umu_mode:
            extra["PROTON_NO_ESYNC"] = "1"
            extra["PROTON_NO_FSYNC"] = "1"
            extra["PROTON_NO_NTSYNC"] = "1"

    # NVIDIA GPU nélküli gépen a PRIME-változók elrontanák az indítást.
    if settings.get("prime_offload") and _has_nvidia_gpu():
        extra["__NV_PRIME_RENDER_OFFLOAD"] = "1"
        extra["__GLX_VENDOR_LIBRARY_NAME"] = "nvidia"
        extra["__VK_LAYER_NV_optimus"] = "NVIDIA_only"

    if umu_mode:
        from apps.core import umu

        extra.update(umu_env(game))
        # A játék a umu konténerében fut, de a wineserver -w / -k kívülről is eléri a
        # prefixet, ha a Proton saját wineserver-je fut (2026-12-15-i teszt). A profil
        # "wine_runner"-e umu alatt nem számít.
        runner_bin = umu.proton_bin(settings.get("umu_proton"))
    else:
        # Saját Wine: a wine, wineserver, winecfg stb. a PATH elejéről indul (a winetricks is).
        runner_bin = wine_runner_bin(settings)

    if runner_bin is not None:
        extra["PATH"] = f"{runner_bin}{os.pathsep}{os.environ.get('PATH', '')}"

    # A DXVK csak akkor olvassa a dxvk.conf-ot, ha a játék munkakönyvtárában van,
    # vagy ha a DXVK_CONFIG_FILE rá mutat (a profil a prefix gyökerébe írja).
    dxvk_conf = wine_prefix_path(game) / "drive_c" / "dxvk.conf"

    if dxvk_conf.is_file():
        extra["DXVK_CONFIG_FILE"] = str(dxvk_conf)

    for key, value in (settings.get("env") or {}).items():
        extra[str(key)] = str(value)

    # cnc-ddraw: a játék mappájában lévő ddraw.dll kell a Wine beépítettje helyett.
    from apps.core import cnc_ddraw

    if cnc_ddraw.wanted(game):
        overrides = extra.get("WINEDLLOVERRIDES", "")

        if "ddraw" not in overrides.lower():
            extra["WINEDLLOVERRIDES"] = ";".join(part for part in (overrides, "ddraw=n,b") if part)

    return extra


def wine_env_for_game(game: dict) -> dict:
    env = os.environ.copy()
    env["WINEPREFIX"] = str(wine_prefix_path(game))
    env.update(wine_extra_env(game))
    return env


def tool_env_for_game(game: dict) -> dict:
    """
    Környezet a kézzel megnyitott eszközökhöz (winecfg, regedit). umu alatt a
    "runinprefix" mód nem várja meg, hogy a prefixben futó játék kilépjen.
    """

    env = wine_env_for_game(game)

    if uses_umu(game):
        env["PROTON_VERB"] = "runinprefix"

    return env


HEARTBEAT_SECONDS = 15


def _run(
    command: list[str],
    env: dict,
    timeout: int,
    should_cancel: Callable[[], bool] | None = None,
    output: Callable[[str], None] | None = None,
) -> int | None:
    """
    Lefuttat egy parancsot; megszakítható. Visszatérés: kilépési kód, None ha időtúllépés/megszakítás.

    Az `output` függvény soronként megkapja a parancs kimenetét, és ha egy ideig
    nincs új kimenet, jelzi, hogy a parancs még fut (így látszik, hogy lassú-e vagy elakadt).
    """

    if output:
        output("$ " + " ".join(command))

    process = subprocess.Popen(
        command,
        env=env,
        stdout=subprocess.PIPE if output else subprocess.DEVNULL,
        stderr=subprocess.STDOUT if output else subprocess.DEVNULL,
        text=True,
        errors="replace",
    )

    last_activity = [time.monotonic()]

    if output:
        def read_lines() -> None:
            for line in process.stdout:
                last_activity[0] = time.monotonic()
                output(line.rstrip())

        reader = threading.Thread(target=read_lines, daemon=True)
        reader.start()

    started = time.monotonic()
    deadline = started + timeout

    while process.poll() is None:
        if (should_cancel and should_cancel()) or time.monotonic() > deadline:
            process.kill()

            if output:
                output("[megszakítva vagy időtúllépés]")

            return None

        if output and time.monotonic() - last_activity[0] > HEARTBEAT_SECONDS:
            last_activity[0] = time.monotonic()
            output(f"[még fut, {int(time.monotonic() - started)} mp telt el, nincs új kimenet]")

        time.sleep(0.2)

    if output:
        reader.join(timeout=2)
        output(f"[kész, kilépési kód: {process.returncode}]")

    return process.returncode


def _create_wine_prefix(game, env, arch, new_prefix, should_cancel, output, say) -> None:
    """A prefix létrehozása / frissítése a Wine-nal (wineboot)."""

    # Gecko/Mono telepítő felugró ablakok nélkül; a prefix architektúráját
    # csak létrehozáskor szabad megadni (meglévő prefixnél hibát okozna).
    boot_env = dict(env, WINEDLLOVERRIDES="mscoree,mshtml=", WINEDEBUG="-all")

    if new_prefix and arch in ("win32", "win64"):
        boot_env["WINEARCH"] = arch

    _check_wine_available(env, arch if new_prefix else None)

    say("A Wine-prefix létrehozása...")

    try:
        code = _run(
            ["wineboot", "--init"], dict(boot_env, WINEDEBUG="err+all"), 120, should_cancel, output
        )
    except OSError as error:
        logger.warning("Nem sikerült előkészíteni a Wine-prefixet: %s", error)
        raise WineSetupError(f"A Wine-prefix létrehozása nem sikerült: {error}") from error

    if should_cancel and should_cancel():
        return

    # A prefix registry-fájljai csak a wineserver kilépésekor íródnak ki.
    if output:
        output("[várakozás a Wine-folyamatokra (wineserver -w)]")

    wait_for_prefix_processes(game, timeout=60)

    if should_cancel and should_cancel():
        return

    if code is None:
        raise WineSetupError(
            "A Wine-prefix létrehozása időtúllépés miatt megszakadt (wineboot, 120 mp). "
            "A részletek a játék Tulajdonságok ablakában, a Naplók fülön vannak."
        )

    prefix = wine_prefix_path(game)

    if code != 0 or not (prefix / "system.reg").exists():
        logger.warning("A wineboot hibával állt le (kód: %s), a prefix nem jött létre: %s", code, prefix)
        raise WineSetupError(
            f"A Wine-prefix nem jött létre (a wineboot kilépési kódja: {code}).\n\n"
            "A részletek a játék Tulajdonságok ablakában, a Naplók fülön vannak "
            "(telepítés közben: Részletek megjelenítése)."
        )


# Az első umu-run letölti a Protont és a Steam Runtime-ot (együtt kb. 1 GB).
UMU_PREFIX_TIMEOUT = 3600


def _create_umu_prefix(game, env, arch, should_cancel, output, say) -> None:
    """
    A prefix létrehozása / frissítése a umu-val: a `umu-run ""` a Proton szokásos
    prefixét készíti el (DXVK, VKD3D, betűkészletek, Wine Mono), és kilép.
    """

    from apps.core import umu

    if not umu.available():
        raise WineSetupError(
            "A játék umu-val (Proton) futna, de a umu-run nem használható.\n\n"
            + umu.unavailable_reason()
        )

    if arch == "win32" and output:
        output("[umu: a Proton-prefix mindig 64 bites, a 32 bites programok is futnak benne]")

    first_run = umu.proton_dir((game.get("wine_settings") or {}).get("umu_proton")) is None
    say(
        "A Proton-prefix létrehozása (umu)..."
        + ("\nAz első alkalommal a umu letölti a Protont és a Steam Runtime-ot "
           "(kb. 1 GB), ez eltarthat egy ideig." if first_run else "")
    )

    if output:
        output(f"[umu: GAMEID={env.get('GAMEID')}]")

    try:
        code = _run(
            [*wine_launcher(game), ""], dict(env, WINEDEBUG="err+all"), UMU_PREFIX_TIMEOUT,
            should_cancel, output,
        )
    except OSError as error:
        raise WineSetupError(f"A umu-run nem indítható: {error}") from error

    if should_cancel and should_cancel():
        return

    if code is None:
        raise WineSetupError(
            "A Proton-prefix létrehozása időtúllépés miatt megszakadt (umu-run). "
            "A részletek a játék Tulajdonságok ablakában, a Naplók fülön vannak."
        )

    prefix = wine_prefix_path(game)

    # A `umu-run ""` kilépési kódja 1 (nincs mit futtatni), ezért a prefix meglétét nézzük.
    if not (prefix / "system.reg").exists():
        logger.warning("A umu-run után nincs prefix (kód: %s): %s", code, prefix)
        raise WineSetupError(
            f"A Proton-prefix nem jött létre (a umu-run kilépési kódja: {code}).\n\n"
            "A részletek a játék Tulajdonságok ablakában, a Naplók fülön vannak "
            "(telepítés közben: Részletek megjelenítése)."
        )


def apply_wine_settings(
    game: dict,
    progress: Callable[[str], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    output: Callable[[str], None] | None = None,
) -> None:
    settings = game.get("wine_settings") or default_wine_settings()
    windows_version = settings.get("windows_version", DEFAULT_WINDOWS_VERSION)

    def say(message: str) -> None:
        if progress:
            progress(message)

    def cancelled() -> bool:
        return bool(should_cancel and should_cancel())

    prefix = wine_prefix_path(game)
    prefix.mkdir(parents=True, exist_ok=True)

    env = wine_env_for_game(game)
    new_prefix = not (prefix / "system.reg").exists()
    arch = settings.get("arch")
    umu_mode = uses_umu(game)
    launcher = wine_launcher(game)

    if umu_mode:
        _create_umu_prefix(game, env, arch, should_cancel, output, say)

        if cancelled():
            return

        # Az első umu-run tölti le a Protont: a PATH (wineserver) csak most állítható be.
        env = wine_env_for_game(game)
    else:
        _create_wine_prefix(game, env, arch, new_prefix, should_cancel, output, say)

        if cancelled():
            return

    if new_prefix:
        # A Dokumentumok, Asztal stb. ne a valódi saját mappáidra mutasson: a játék
        # beállításai és mentései a prefixben maradjanak (lásd prefix_isolation.py).
        from apps.core.prefix_isolation import isolate_prefix

        isolated = isolate_prefix(prefix)

        if isolated and output:
            output("[elszigetelt mappák a prefixben: " + ", ".join(isolated) + "]")

    # umu alatt az általános profil Windows 7-e helyett a Proton alapértelmezése (Windows 10)
    # marad: csak a játékra szabott profil / kézi beállítás vált Windows-verziót.
    generic = settings.get("profile", DEFAULT_PROFILE) == DEFAULT_PROFILE
    skip_version = umu_mode and generic and windows_version == DEFAULT_WINDOWS_VERSION

    if not skip_version:
        say("Windows-verzió beállítása...")
        _set_windows_version(env, windows_version, launcher)

    for entry in settings.get("registry") or []:
        key, name = entry.get("key"), entry.get("name")

        if not key or not name:
            continue

        _run(
            [*launcher, "reg", "add", key, "/v", str(name), "/t",
             entry.get("type", "REG_SZ"), "/d", str(entry.get("value", "")), "/f"],
            dict(env, WINEDEBUG="-all"), 120, should_cancel, output,
        )

    for relative, content in (settings.get("files") or {}).items():
        target = (prefix / "drive_c" / relative).resolve()

        if not target.is_relative_to((prefix / "drive_c").resolve()):
            logger.warning("A profil fájlja a prefixen kívülre mutat, kihagyva: %s", relative)
            continue

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(content), encoding="utf-8")

    if new_prefix:
        from apps.core.game_files import restore_into_prefix

        restored = restore_into_prefix(game)

        if restored and output:
            output(f"[{restored} mentett beállítófájl visszamásolva (pl. game.cfg)]")

    if output:
        output("[várakozás a Wine-folyamatokra (wineserver -w)]")

    wait_for_prefix_processes(game, timeout=60)

    # A .NET-es programokhoz (pl. a Worms 2 Plus segédprogramjai) kell; a winetricks előtt,
    # hogy annak .NET-függő komponensei is lássák. Hiba esetén a többi lépés folytatódik.
    mono_error: str | None = None

    # A Proton a saját Wine Mono-ját már a prefix létrehozásakor feltelepíti.
    if settings.get("wine_mono") and not umu_mode and not cancelled():
        from apps.core import wine_mono

        if not wine_mono.is_installed(prefix):
            say("Wine Mono (.NET) telepítése...\nAz első alkalommal le is tölti (kb. 80 MB).")

            try:
                wine_mono.install(prefix, env, wine_runner_bin(settings), output)
            except wine_mono.WineMonoError as error:
                logger.warning("%s", error)
                mono_error = str(error)

                if output:
                    output(f"[{error}]")

    # cnc-ddraw: már most a gyorsítótárba kerül, hogy az első indításhoz ne kelljen internet.
    # Hiba esetén az indítás újra megpróbálja.
    if settings.get("cnc_ddraw") and not cancelled():
        from apps.core import cnc_ddraw

        if not cnc_ddraw.is_cached():
            say("A cnc-ddraw (DirectDraw-skálázó) letöltése...")

            try:
                cnc_ddraw.download(output)
            except cnc_ddraw.CncDdrawError as error:
                logger.warning("%s", error)

                if output:
                    output(f"[{error} Az első indításkor újra megpróbálom.]")

    verbs = [str(verb) for verb in settings.get("winetricks") or []]

    if umu_mode:
        from apps.core.umu import PROTON_BUILTIN_VERBS

        skipped = [verb for verb in verbs if verb.lower() in PROTON_BUILTIN_VERBS]
        verbs = [verb for verb in verbs if verb.lower() not in PROTON_BUILTIN_VERBS]

        if skipped and output:
            output("[a Proton már tartalmazza, kihagyva: " + ", ".join(skipped) + "]")

    if verbs and not cancelled():
        verbs = _known_winetricks_verbs(verbs)

    if verbs and not cancelled():
        # umu alatt a Proton saját winetricks-e fut (a protonfixes mappájából, a -q-t a umu teszi hozzá).
        if umu_mode:
            winetricks = [*launcher, "winetricks"]
        elif shutil.which("winetricks") is None:
            logger.warning("A winetricks nincs telepítve, a komponensek kimaradtak: %s", verbs)
            raise RuntimeError("A winetricks nincs telepítve, ezért a profil komponensei kimaradtak.")
        else:
            winetricks = ["winetricks", "-q"]

        # Komponensenként külön futtatjuk: egyetlen hibás komponens (pl. a vcrun2012
        # 64 bites telepítője Wine 10 alatt) ne állítsa meg az utána következőket.
        failed: list[str] = []

        for number, verb in enumerate(verbs, start=1):
            if cancelled():
                break

            say(f"Komponens telepítése ({number}/{len(verbs)}): {verb}\nEz percekig is eltarthat.")
            code = _run([*winetricks, verb], env, 1800, should_cancel, output)

            if code not in (0, None):
                failed.append(verb)

                if output:
                    output(f"[a(z) {verb} komponens hibával állt le (kód: {code}), a többi folytatódik]")

        if failed:
            raise RuntimeError(
                "Egyes winetricks-komponensek nem települtek: " + ", ".join(failed) + ". "
                + ("A többi települt, a prefix használható. " if len(failed) < len(verbs) else "")
                + "Kézzel pótolható: "
                + ("umu-run winetricks <komponens>" if umu_mode else "winetricks -q <komponens>")
                + " (a játék WINEPREFIX-ével)."
                + (f"\n\n{mono_error}" if mono_error else "")
            )

    if mono_error:
        raise RuntimeError(
            f"{mono_error}\n\nA prefix használható, de a .NET-es programok nem indulnak. "
            "Kézzel pótolható: wine msiexec /i wine-mono-<verzió>-x86.msi (a játék WINEPREFIX-ével)."
        )


def _check_wine_available(env: dict, arch: str | None = None) -> None:
    """
    Még a wineboot előtt kiszűri a biztosan hibás eseteket, hogy érthető üzenet
    jelenjen meg a winetricks-komponensek hosszú hibalistája helyett.
    """

    from apps.core import dependencies

    if shutil.which("wine", path=env.get("PATH")) is None:
        raise WineSetupError(
            "Nincs telepítve Wine, és a játék profilja sem ad meg letöltött Wine-verziót.\n\n"
            "Telepítsd a Wine-t a Súgó > Első lépések (varázsló) menüponttal, vagy kézzel:\n"
            + dependencies.manual_command(["wine", dependencies.WINE32_PACKAGE])
        )

    wine_path = shutil.which("wine", path=env.get("PATH")) or ""
    system_wine = not str(Path(wine_path).resolve()).startswith(str(WINE_RUNNERS_DIR.resolve()))

    # A rendszer Wine-jával 64 bites prefixhez a wine64 csomag is kell (Debianon a "wine"
    # csomag nem húzza be, ha a wine32 már fent van).
    if arch == "win64" and system_wine and dependencies.wine64_support() is None:
        raise WineSetupError(
            "Ehhez a játékhoz 64 bites Wine-prefix kell, de hiányzik a Wine 64 bites része "
            "(wine64).\n\n"
            "Telepítsd a Súgó > Első lépések (varázsló) menüponttal, vagy kézzel:\n"
            + dependencies.manual_command([dependencies.WINE64_PACKAGE])
        )

    if dependencies.wine32_support() is None:
        raise WineSetupError(
            "Hiányzik a Wine 32 bites része (wine32:i386), ezért a Wine-prefix nem hozható létre. "
            "A 32 bites Windows-játékokhoz, a telepítőkhöz és a letöltött Wine-verziókhoz is kell.\n\n"
            "Telepítsd a Súgó > Első lépések (varázsló) menüponttal, vagy kézzel:\n"
            + dependencies.manual_command([dependencies.WINE32_PACKAGE])
        )


def _known_winetricks_verbs(verbs: list[str]) -> list[str]:
    """
    Kiszűri a winetricks által nem ismert komponenseket, mert egyetlen ismeretlen
    név az egész telepítést megbuktatná.
    """

    if shutil.which("winetricks") is None:
        return verbs

    try:
        result = subprocess.run(
            ["winetricks", "list-all"], capture_output=True, text=True, timeout=60
        )
    except (OSError, subprocess.TimeoutExpired):
        return verbs

    known = {line.split()[0] for line in result.stdout.splitlines() if line.strip()}

    if not known:
        return verbs

    unknown = [verb for verb in verbs if verb not in known]

    if unknown:
        logger.warning("Ismeretlen winetricks-komponensek kihagyva: %s", unknown)

    return [verb for verb in verbs if verb in known]


def _set_windows_version(env: dict, windows_version: str, launcher: list[str] | None = None) -> None:
    """A prefix Windows-verziója; a launcher ["wine"] vagy ["umu-run"] (lásd wine_launcher)."""

    for flag in ("-v", "/v"):
        try:
            result = subprocess.run(
                [*(launcher or ["wine"]), "winecfg", flag, windows_version],
                env=env,
                check=False,
                capture_output=True,
                timeout=120,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            logger.warning("Nem sikerült beállítani a Windows-kompatibilitási módot: %s", error)
            return

        if result.returncode == 0:
            return

    logger.warning(
        "A winecfg egyik hívása sem sikerült, a kompatibilitási mód beállítása kimaradt."
    )


def _gamescope_binary() -> str | None:
    # Debianon a /usr/games gyakran nincs benne a PATH-ban (pl. menüből indított alkalmazásnál).
    return shutil.which("gamescope") or (
        "/usr/games/gamescope" if os.access("/usr/games/gamescope", os.X_OK) else None
    )


def _screen_size() -> tuple[int, int]:
    """Az elsődleges kijelző mérete; ha nem derül ki, 1920x1080."""

    try:
        from PySide6.QtGui import QGuiApplication

        screen = QGuiApplication.primaryScreen()

        if screen is not None:
            size = screen.size() * screen.devicePixelRatio()
            return int(size.width()), int(size.height())
    except Exception as error:  # nincs Qt vagy nincs futó alkalmazás
        logger.debug("A kijelző mérete nem derült ki: %s", error)

    return 1920, 1080


def gamescope_prefix(settings: dict) -> list[str]:
    """
    Wayland alatt az XWayland nem vált képernyőfelbontást, ezért a régi, kis
    felbontású játék a sarokba kerülne. A gamescope a játék képét (képarányt
    megtartva, oldalt fekete sávval) a teljes képernyőre skálázza. Csak akkor
    él, ha be van kapcsolva és telepítve van.
    """

    binary = _gamescope_binary()

    from apps.core.display_session import gamescope_enabled

    if not gamescope_enabled(settings) or binary is None:
        return []

    resolution = str(settings.get("resolution", DEFAULT_RESOLUTION)).strip().lower()
    screen_w, screen_h = _screen_size()

    if resolution in ("auto", ""):
        # A játék belső felbontását nem rögzítjük: több, eltérő felbontású programot
        # futtató lemezeknél (pl. 800x600-as menü, abból indított 640x480-as játék).
        return [binary, "-f", "-W", str(screen_w), "-H", str(screen_h), "-S", "fit", "--"]

    width, _, height = resolution.partition("x")

    if not (width.isdigit() and height.isdigit()):
        return []

    # A -W/-H nélkül a gamescope kimenete a játék saját méretével egyezne, vagyis nem nagyítana.
    return [
        binary, "-f",
        "-w", width, "-h", height,
        "-W", str(screen_w), "-H", str(screen_h),
        "-S", "fit",
        "--",
    ]


# A gamescope addig fut, amíg a gyerekfolyamatai élnek. A játék kilépése után a prefix
# wineserver-je / winedevice.exe-je még életben marad, ezért a gamescope-ablak
# "nem válaszol" állapotban beragadna. Ezért a játék után leállítjuk a prefix Wine-folyamatait.
# umu alatt a wineserver a PATH-ban lévő Proton-wineserver (lásd wine_extra_env).
def _gamescope_child_script(launcher: list[str]) -> str:
    return f'{shlex.join(launcher)} "$1"; wineserver -k'


def build_wine_command(game: dict, executable_path: str) -> list[str]:
    settings = game.get("wine_settings") or default_wine_settings()
    resolution = settings.get("resolution", DEFAULT_RESOLUTION)
    scaler = gamescope_prefix(settings)
    launcher = wine_launcher(game)

    if settings.get("fullscreen"):
        # Virtuális asztal nélkül: a játék a saját teljes képernyős módját használja.
        if scaler:
            return [*scaler, "sh", "-c", _gamescope_child_script(launcher), "sh", executable_path]

        return [*launcher, executable_path]

    return [
        *launcher,
        "explorer",
        f"/desktop=retro-game-launcher,{resolution}",
        executable_path,
    ]


def build_wine_exec_string(game: dict, executable_path: str, quote) -> str:
    settings = game.get("wine_settings") or default_wine_settings()
    resolution = settings.get("resolution", DEFAULT_RESOLUTION)
    prefix = wine_prefix_path(game)
    launcher_list = wine_launcher(game)
    launcher = " ".join(quote(part) for part in launcher_list)

    scaler = " ".join(gamescope_prefix(settings))
    scaler = f"{scaler} " if scaler else ""

    if settings.get("fullscreen") and scaler:
        # A .desktop Exec idézőjelezésében a $ jelet külön kell escape-elni.
        script = quote(_gamescope_child_script(launcher_list)).replace("$", "\\\\$")
        command = f"{scaler}sh -c {script} sh {quote(executable_path)}"
    elif settings.get("fullscreen"):
        command = f"{launcher} {quote(executable_path)}"
    else:
        command = (
            f"{launcher} explorer /desktop=retro-game-launcher,{resolution} "
            f"{quote(executable_path)}"
        )

    env_parts = [f"WINEPREFIX={quote(str(prefix))}"]
    env_parts += [f"{key}={quote(value)}" for key, value in wine_extra_env(game).items()]

    return f"env {' '.join(env_parts)} {command}"


def _drive_marked_as_cdrom(game: dict, letter: str) -> bool:
    """Igaz, ha a prefix registryjében a meghajtó már CD-ROM típusú (nem kell Wine-t indítani)."""

    try:
        text = (wine_prefix_path(game) / "system.reg").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False

    wanted = f'"{letter}:"="cdrom"'.lower()
    return any(line.strip().lower() == wanted for line in text.splitlines())


def mark_drive_as_cdrom(game: dict, letter: str = "r") -> None:
    """
    A prefix ISO-meghajtóját (R:) CD-ROM típusúnak jelöli (lemezellenőrzésekhez).

    A wineserver a meghajtók típusát csak induláskor olvassa be, ezért a jelölés
    után megvárjuk, hogy az átmenetileg elindított wineserver leálljon; így a játék
    már friss szerverrel indul, és látja a CD-t (különben csak a második indításkor).
    """

    if _drive_marked_as_cdrom(game, letter):
        return

    try:
        subprocess.run(
            [*wine_launcher(game), "reg", "add", r"HKLM\Software\Wine\Drives", "/v", f"{letter}:",
             "/t", "REG_SZ", "/d", "cdrom", "/f"],
            env=dict(wine_env_for_game(game), WINEDEBUG="-all"),
            check=False,
            capture_output=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        logger.warning("A D: meghajtó CD-ROM jelölése nem sikerült: %s", error)
        return

    wait_for_prefix_processes(game, timeout=20)


def start_wine_installer(game: dict, installer_path: str) -> subprocess.Popen:
    """
    Elindítja a telepítőt a játék prefixében (nem vár meg semmit).

    Szándékosan NEM `wine explorer /desktop=...` virtuális asztallal fut: a
    rendszernapló szerint az X11-es KWin a virtuális asztal ablakának
    bezárásakor XCB-hibákat dobott, és lefagyott.
    """

    return subprocess.Popen(
        [*wine_launcher(game), installer_path],
        env=wine_env_for_game(game),
        cwd=str(Path(installer_path).parent),
    )


# A Wine saját háttérfolyamatai: ezek a telepítő kilépése után is futhatnak,
# és a wineserver leállásakor maguktól kilépnek.
_SYSTEM_PROCESSES = {
    "services.exe", "winedevice.exe", "plugplay.exe", "explorer.exe", "svchost.exe",
    "rpcss.exe", "conhost.exe", "winemenubuilder.exe", "start.exe", "tabtip.exe",
    "wineboot.exe", "mscorsvw.exe",
    # Proton: a steam.exe indítja a programot, a xalia.exe az akadálymentesítési segédje.
    "steam.exe", "xalia.exe",
}

# A umu / Steam Runtime Unix-oldali folyamatai: a WINEPREFIX-et ők is öröklik.
_UMU_HELPER_PROCESSES = {"python3", "python", "umu-run", "bwrap", "reaper", "gamescopereaper"}
_UMU_HELPER_PREFIXES = ("steam-runtime", "pressure-vessel", "pv-", "srt-")


def _is_helper_process(lowered_name: str) -> bool:
    return lowered_name in _UMU_HELPER_PROCESSES or lowered_name.startswith(_UMU_HELPER_PREFIXES)


def _process_prefix(pid_dir: Path) -> str | None:
    try:
        environ = (pid_dir / "environ").read_bytes()
    except OSError:
        return None

    for entry in environ.split(b"\0"):
        if entry.startswith(b"WINEPREFIX="):
            return entry[len(b"WINEPREFIX="):].decode(errors="replace")

    return None


def _process_name(pid_dir: Path) -> str:
    try:
        first = (pid_dir / "cmdline").read_bytes().split(b"\0", 1)[0].decode(errors="replace")
    except OSError:
        return ""

    # A Wine a Windows-útvonalat írja a parancssorba (C:\\windows\\system32\\...).
    return first.replace("\\", "/").rsplit("/", 1)[-1].strip()


def prefix_user_processes(game: dict) -> list[str]:
    """
    A játék prefixében futó, nem rendszer Wine-folyamatok neve (pl. a telepítő
    ideiglenes másolata, amit az indító setup.exe kilépés előtt elindított).
    """

    prefix = os.path.realpath(wine_prefix_path(game))
    names: list[str] = []

    for pid_dir in Path("/proc").iterdir():
        if not pid_dir.name.isdigit() or int(pid_dir.name) == os.getpid():
            continue

        found = _process_prefix(pid_dir)

        if found is None or os.path.realpath(found) != prefix:
            continue

        name = _process_name(pid_dir)

        lowered = name.lower()

        # A Wine Unix-oldali segédprogramjai (wineserver64, wine64-preloader...).
        if lowered.startswith("wine") and not lowered.endswith(".exe"):
            continue

        if name and lowered not in _SYSTEM_PROCESSES and not _is_helper_process(lowered):
            names.append(name)

    return sorted(set(names), key=str.lower)


def _process_age_seconds(pid_dir: Path) -> float | None:
    try:
        fields = (pid_dir / "stat").read_text().rsplit(")", 1)[1].split()
        start_ticks = int(fields[19])
        uptime = float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return None

    return uptime - start_ticks / os.sysconf("SC_CLK_TCK")


ORPHAN_MIN_AGE = 10


def prefix_has_wineserver(game: dict) -> bool:
    """Fut-e wineserver a játék prefixéhez (vagyis fut-e benne valami, pl. maga a játék)."""

    prefix = os.path.realpath(wine_prefix_path(game))

    for pid_dir in Path("/proc").iterdir():
        if not pid_dir.name.isdigit():
            continue

        found = _process_prefix(pid_dir)

        if (
            found is not None
            and os.path.realpath(found) == prefix
            and _process_name(pid_dir).lower().startswith("wineserver")
        ):
            return True

    return False


def kill_orphaned_prefix_processes(game: dict) -> int:
    """
    A prefix árva folyamatainak leállítása: ha a prefixhez nem fut wineserver, a
    benne maradt folyamatok (pl. egy összeomlott gamescope után a winedevice.exe és a
    gamescopereaper) már nem működhetnek, de foglalják a felcsatolt lemezt (2026-11-20).
    A frissen (ORPHAN_MIN_AGE mp-en belül) indult folyamatokhoz nem nyúl. Visszaadja a
    leállított folyamatok számát.
    """

    prefix = os.path.realpath(wine_prefix_path(game))
    members: list[tuple[int, str]] = []

    for pid_dir in Path("/proc").iterdir():
        if not pid_dir.name.isdigit() or int(pid_dir.name) == os.getpid():
            continue

        found = _process_prefix(pid_dir)

        if found is None or os.path.realpath(found) != prefix:
            continue

        name = _process_name(pid_dir)

        # Fut a wineserver: a prefix él (pl. fut a játék), nincs árva.
        if name.lower().startswith("wineserver"):
            return 0

        age = _process_age_seconds(pid_dir)

        if age is not None and age < ORPHAN_MIN_AGE:
            continue

        members.append((int(pid_dir.name), name))

    if not members:
        return 0

    logger.info(
        "A prefix árva folyamatainak leállítása (%s): %s",
        prefix, ", ".join(f"{name} ({pid})" for pid, name in members),
    )

    for signal_number in (signal.SIGTERM, signal.SIGKILL):
        for pid, _name in members:
            try:
                os.kill(pid, signal_number)
            except ProcessLookupError:
                continue
            except PermissionError as error:
                logger.warning("Az árva folyamat (%s) nem állítható le: %s", pid, error)

        deadline = time.monotonic() + 3

        while time.monotonic() < deadline and any(Path(f"/proc/{pid}").exists() for pid, _ in members):
            time.sleep(0.1)

    return len(members)


def wait_for_prefix_processes(game: dict, timeout: int = 30) -> None:
    """Megvárja, hogy a prefixben ne fusson több Wine-folyamat (pl. a telepítő háttérfolyamatai)."""

    try:
        subprocess.run(
            ["wineserver", "-w"],
            env=wine_env_for_game(game),
            check=False,
            capture_output=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        logger.debug("A wineserver várakozás megszakadt: %s", error)

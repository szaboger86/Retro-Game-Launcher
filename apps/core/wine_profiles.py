"""
Retro Game Launcher - játékonkénti Wine-profilok

Egy profil egy játék (vagy játékcsalád) Wine-beállításait írja le: a prefix
architektúráját, a Windows-verziót, a winetricks-komponenseket, a
regisztrybejegyzéseket, a környezeti változókat és a prefixbe másolandó
fájlokat. A profil a játék "wine_settings" mezőjébe másolódik, így utólag
játékonként szabadon módosítható (games.json).

A profilok a Games/ mappában lévő leírásokból (Crysis, Harry Potter, DCCD002)
készültek, ThinkPad-on és más gépeken szerzett tapasztalatok alapján. A
Lenovo LOQ-n ezek kiindulópontok: ha valami nem megy, itt (vagy a játék
wine_settings mezőjében) kell finomítani.

Támogatott kulcsok (mind elhagyható):
  windows_version  winecfg verzió azonosító (win95, winxp, win7, win10 ...)
  resolution       ablakos felbontás ("1024x768")
  fullscreen       True: virtuális asztal nélkül indul
  arch             "win32" vagy "win64" (csak a prefix létrehozásakor számít)
  winetricks       winetricks-komponensek listája
  registry         [{"key": "HKCU\\...", "name": "...", "value": "...", "type": "REG_SZ"}]
  env              extra környezeti változók
  files            {"drive_c-hez viszonyított útvonal": "tartalom"}
  umu              a futtató (apps/core/umu.py): nincs megadva = automatikus (új prefix umu-val,
                   ha a umu-launcher működik; a Wine-os prefix Wine-nal marad), True = umu
                   (Proton), False = Wine (kivétel, ha a játék Protonnal nem megy)
  umu_game_id      a umu-adatbázis azonosítója (pl. "umu-17300"); nélküle a launcher a név /
                   indítófájl alapján keresi ki, ennek alapján fut a protonfixes
  umu_proton       rögzített Proton (mappanév a ~/.local/share/Steam/compatibilitytools.d
                   alatt, vagy abszolút útvonal); nélküle a umu a legfrissebb UMU-Protont használja
  wine_runner      a Wine mappája (név a ~/Games/runners alatt, vagy abszolút útvonal);
                   nélküle a rendszer Wine-ja fut (umu alatt nem számít)
  keep_paths       a prefix felhasználói mappájához (drive_c/users/<név>) viszonyított fájlok /
                   mappák, amik a "Játéklista mentése" exportba kerülnek és új prefixbe
                   visszamásolódnak (pl. game.cfg: felbontás)
  config_values    {"felhasználói mappához (vagy C:/-rel a drive_c-hez) viszonyított fájl":
                   {"kulcs": "érték"}}: minden indítás előtt beíródik a játék beállítófájljába;
                   {screen_width} / {screen_height}: a kijelző natív felbontása
  executable       a játék indítófájlja a prefix drive_c mappájához viszonyítva
                   (felülírja a parancsikonból talált jelöltet)
  installer        ISO-s telepítésnél a telepítő a lemez gyökeréhez viszonyítva
                   (felülírja az autorun.inf / setup.exe alapján talált jelöltet)
  wine_mono        True: a prefix létrehozásakor a Wine-hoz illő Wine Mono (.NET) is
                   települ (letöltés a ~/.cache/wine-ba, apps/core/wine_mono.py)
  addons           az alapjáték után telepítendő kiegészítők (javítócsomag, mod):
                   [{"label": "név", "pattern": "fájlnévminta*.exe", "description": "..."}];
                   a launcher a telepítő (ISO) mappájában keresi, és felajánlja a telepítését
  install_note     rövid tájékoztató (egyszerű HTML) a játék-felvétel varázsló Befejezés
                   oldalán, telepítős Wine-játéknál: mire figyeljen a felhasználó telepítés közben
  disable_sync     True: WINEESYNC=0 és WINEFSYNC=0
  prime_offload    True: az NVIDIA dGPU használata hibrid grafikán (PRIME)
  gamescope        True: a játék képét gamescope-pal skálázza teljes képernyőre
                   (Wayland alatt kell a kis felbontású játékoknak; a "resolution"
                   a játék saját felbontása)
  cnc_ddraw        True (vagy szótár a ddraw.ini [ddraw] kulcsaival): a cnc-ddraw
                   DirectDraw-cserét a játék mappájába teszi, ami a régi 2D-s játékok
                   képét bármilyen felbontásnál a teljes képernyőre skálázza
                   (apps/core/cnc_ddraw.py; ddraw=n,b override automatikusan)
  kwin_fullscreen  True: KDE alatt indításkor felajánl egy KWin-ablakszabályt, ami a
                   játék (gamescope-nál a gamescope) ablakát teljes képernyőre kényszeríti
                   (apps/core/kwin_rules.py)

A profil "disc_executable" kulcsa (a "settings" mellett) a lemezről futó játék (nincs
telepítője) indítófájlja a lemez gyökeréhez képest: ha a játékot telepítősként, ISO-val
veszik fel, a launcher Játék CD-ként rögzíti (pl. DCCD002), nem futtat telepítőt.

A profil "cnc_ddraw_paths" kulcsa (a "settings" mellett) a lemez azon mappái (a lemez
gyökeréhez képest), ahová indításkor cnc-ddraw kerül (az írható lemezrétegbe), pl. egy
demólemez 256 színű DirectDraw-os demóinál; a ddraw=n,b override ilyenkor is beáll.

A profil "saves" kulcsa (a "settings" mellett, így nem másolódik a játékba) a
játékmentések és a játék beállításainak helyét adja meg a Tulajdonságok ablak
Mentések fülének (apps/core/game_saves.py); az útvonalak a keep_paths jelölését
követik.

A profil "cover" kulcsa (szintén a "settings" mellett) a programmal szállított
borítókép útvonala a program mappájához viszonyítva (pl. "cover/Crysis/kep.png");
nélküle a cover/<a játék neve>/ mappa képe érvényes (apps/core/covers.py).
"""

from __future__ import annotations

import copy
import re


DEFAULT_PROFILE_ID = "default"


# D3DX9 összes kiadása, ahogy a Harry Potter / DCCD002 leírás is használja.
_D3DX9_ALL = [f"d3dx9_{n}" for n in range(24, 44)]


PROFILES: dict[str, dict] = {
    "default": {
        "label": "Általános (Windows 7)",
        "match": [],
        "settings": {
            "windows_version": "win7",
            "resolution": "1024x768",
        },
    },
    "dccd002": {
        "label": "DCCD002 (ISO, 32 bites)",
        "match": ["dccd002"],
        "cover": "icons/DCCD002.png",
        # A lemez 256 színű DirectDraw-os demói Wine alatt fekete képet adnak; a cnc-ddraw
        # a demó mappájába kerül (az írható rétegbe), a menüt és a többi demót nem érinti.
        # Time Commando (TIMEWIN.EXE): kis felbontású DirectDraw, cnc-ddraw nélkül a gamescope
        # 800x600-as képének bal felső negyedébe kerül (2026-11-20).
        "cnc_ddraw_paths": ["demok/Lordor2", "demok/TIME"],
        # Lemezről futó játék (nincs telepítője): telepítősként felvéve is Játék CD lesz.
        "disc_executable": "DCCD002.exe",
        "settings": {
            "windows_version": "win10",
            "resolution": "800x600",
            "fullscreen": True,
            # A user tesztje szerint (2026-11-20) Waylanden ez a legjobb: gamescope nélkül,
            # cnc-ddraw a lemez gyökerében (DCCD002.exe mellett) és a demók mappáiban, a
            # dccd002.exe ablaka KDE-ablakszabállyal teljes képernyős. X11-en eddig rosszabb.
            "gamescope": False,
            "cnc_ddraw": True,
            "kwin_fullscreen": True,
            "arch": "win32",
            # A nfo szerint kompatibilitási mód nélkül van hang és MIDI is,
            # Win95 módban nincs MIDI - ezért marad a Win10.
            "winetricks": _D3DX9_ALL + ["directplay", "dinput", "dinput8", "vcrun6"],
        },
    },
    "harry-potter": {
        "label": "Harry Potter (Windows XP, OpenGL ddraw)",
        "match": ["harry potter", "harry-potter"],
        # A játék mappájában lévő save/ csak a gyári képeket tartalmazza.
        "saves": {
            "saves": ["Documents/Harry Potter/Save"],
            "config": ["Documents/Harry Potter/HP.ini", "Documents/Harry Potter/User.ini"],
        },
        "settings": {
            "windows_version": "winxp",
            "resolution": "1024x768",
            "fullscreen": True,
            "gamescope": True,
            # 32 bites játékok (2001-2007): 64 bites prefixben a winetricks d3dx9-telepítése
            # a syswow64 alatti regedit.exe-n múlik, ami gyakrabban akad el.
            "arch": "win32",
            "winetricks": _D3DX9_ALL,
            "registry": [
                {
                    "key": r"HKCU\Software\Wine\Direct3D",
                    "name": "DirectDrawRenderer",
                    "value": "opengl",
                    "type": "REG_SZ",
                },
            ],
        },
    },
    "red-alert": {
        "label": "Red Alert (Windows 95, cnc-ddraw)",
        "match": ["red alert", "redalert"],
        "settings": {
            "windows_version": "win95",
            # A játék 640x400-ban rajzol. A skálázást a cnc-ddraw végzi (eredetileg épp a
            # C&C-hez és a Red Alerthez készült): a beállított felbontástól függetlenül
            # kitölti a képernyőt, Waylanden is. A gamescope -f KDE Waylanden nem érvényesült,
            # és eltérő belső felbontásnál a kép a sarokba került (2026-11-19).
            "resolution": "640x400",
            "fullscreen": True,
            "gamescope": False,
            "cnc_ddraw": True,
            # KDE Waylanden az ablak magától nem lesz teljes képernyős (csak Alt+Enter után).
            "kwin_fullscreen": True,
            "arch": "win32",
            "disable_sync": True,
            # Az ISO AUTORUN.EXE-je csak egy menü; a Win95-ös telepítő közvetlenül indítható.
            "installer": "SETUP95/SETUP.EXE",
        },
    },
    "worms2": {
        "label": "Worms 2 + Worms2 Plus (cnc-ddraw, zene fájlból)",
        "match": ["worms 2", "worms2"],
        "settings": {
            # A 2026-11-19-i ThinkPad-teszt szerint működő recept (docs/WORMS2_WINE_TAPASZTALATOK.md):
            # CD-ről az alapjáték (AUTORUN/GAME/SETUP.EXE), utána a Worms2 Plus 1.7.1 ugyanebbe
            # a prefixbe. A rendszer Wine-jával (Debian 10.0), alapértelmezett 64 bites prefixben fut.
            "windows_version": "win10",
            "arch": "win64",
            # A Plus csomag cnc-ddraw-ja skáláz a teljes képernyőre (ddraw.ini), és a
            # wkReSolution a kijelző natív felbontásán rajzolja a pályát: gamescope nem kell.
            "resolution": "640x480",
            "fullscreen": True,
            "gamescope": False,
            # A játék mappájában lévő DLL-ek kellenek a Wine beépítettjei helyett:
            # ddraw = cnc-ddraw, winmm = a CD-zene a Music/ mappa ogg/flac fájljaiból,
            # dsound / wsock32 = a Plus hang- és hálózati javításai.
            "env": {"WINEDLLOVERRIDES": "ddraw,winmm,dsound,wsock32=n,b"},
            # A frontend.exe a menü; ebből indul a worms2.exe.
            "executable": "Team17/Worms2/frontend.exe",
            # A Plus .NET-es segédprogramjaihoz (start.exe, settings.exe, a telepítő utolsó
            # lépése) kell; a Plus telepítése előtt már a prefixben kell lennie.
            "wine_mono": True,
            # A cnc-ddraw, a zene fájlból és a javítások a Plus csomagban vannak; nélküle a
            # játék Waylanden kicsi, színhibás és zene nélküli. Ugyanabba a prefixbe kell,
            # a meglévő C:\Team17\Worms2 telepítést keresi.
            "addons": [
                {
                    "label": "Worms2 Plus",
                    "pattern": "Worms2_Plus*.exe",
                    "description": (
                        "Közösségi javítócsomag: teljes képernyő (cnc-ddraw), zene CD nélkül, "
                        "hálózati javítások. Nélküle a játék Wine alatt alig használható."
                    ),
                },
            ],
            "install_note": (
                "A telepítés több lépésből áll:"
                "<ol>"
                "<li>Az alapjáték telepítője: a célmappa maradjon <b>C:\\Team17\\Worms2</b>.</li>"
                "<li>A telepítés végén megnyílik a CD indítóablaka. <b>Ebből még ne indítsd "
                "a játékot</b>, csak zárd be: a szükséges javítások még nincsenek fent.</li>"
                "<li>Válaszd ki a játék indítófájlját (<b>frontend.exe</b>).</li>"
                "<li>A launcher felajánlja a <b>Worms2 Plus</b> telepítését: fogadd el. "
                "A telepítője a játék mappáját magától megtalálja.</li>"
                "</ol>"
                "Ezután a játék már a launcherből indítható."
            ),
            # A lemez autorun-ja (Setup.now.exe) Flash/Shockwave-menü, Wine alatt használhatatlan;
            # a játék valódi telepítője (InstallShield) ez.
            "installer": "AUTORUN/GAME/SETUP.EXE",
        },
    },
    "crysis": {
        "label": "Crysis (64 bit, Esync/Fsync nélkül)",
        "match": ["crysis"],
        "cover": "cover/Crysis/Titch-Ix-Game-Crysis.256.png",
        "saves": {
            "saves": ["Documents/My Games/Crysis/SaveGames"],
            "config": ["Documents/My Games/Crysis/game.cfg", "Documents/My Games/Crysis/Profiles"],
        },
        "settings": {
            # A 2026-11-13-i ThinkPad- és LOQ-teszt szerint működő recept
            # (docs/CRYSIS_WINE_TAPASZTALATOK.md, tools/crysis-wine-teszt.sh).
            "windows_version": "winxp64",
            "resolution": "1920x1080",
            "fullscreen": True,
            "arch": "win64",
            # Proton (umu) alatt nem indul megbízhatóan: a Crysis.exe indító „Could not launch
            # main application!”, a Crysis64.exe pedig a másolásvédelem után elrontott mxcsr
            # miatt az AI System-nél kilép (2026-12-16, docs/UMU_TAPASZTALATOK.md, 2.).
            "umu": False,
            # A rendszer Wine-ja (Debian 10.0) mellett a játék az "Initializing AI System"
            # lépésnél rendszeresen kilép (143-as kód), a 10.8-staging-gel működik.
            # A tools/crysis-wine-teszt.sh tölti le a ~/Games/runners alá.
            "wine_runner": "wine-10.8-staging-amd64",
            # A parancsikon a CrysisLauncher.exe-re mutat, ami felvillan és kilép; a 10.8-cal
            # a Bin64/Crysis.exe indító működik (a Crysis64.exe-t is elindítja).
            "executable": "Program Files (x86)/Crytek/Crysis/Bin64/Crysis.exe",
            # A leírás szerint ez kritikus volt a játék indításához (a telepítőnél is).
            "disable_sync": True,
            # A LOQ-n az AMD iGPU és az NVIDIA is működik; az NVIDIA-t a játék
            # beállításainál lehet bekapcsolni (csak NVIDIA GPU-s gépen hat).
            "prime_offload": False,
            "env": {"SDL_VIDEODRIVER": "x11", "WINE_LARGE_ADDRESS_AWARE": "1"},
            # A DXVK nélkül a játék a Wine OpenGL-es wined3d-jén futna.
            "winetricks": ["vcrun2005", "vcrun2013", "dxvk"],
            "files": {"dxvk.conf": "d3d9.maxAvailableMemory = 8192\n"},
            # Waylandon csak a kijelző natív felbontásán jó helyen az egér; minden indítás
            # előtt beíródik. A g_startFirstTime = 0 nélkül a Crysis az első indításkor
            # lefuttatja a hardverfelismerését, és a teljes game.cfg-t a gyári értékekkel
            # (1024x768) írja újra; így a grafikai beállítások a menüben állíthatók.
            "config_values": {
                "Documents/My Games/Crysis/game.cfg": {
                    "r_Width": "{screen_width}",
                    "r_Height": "{screen_height}",
                    "g_startFirstTime": "0",
                },
            },
            # A felbontás (game.cfg) és a játékosprofilok; a mentések (SaveGames) nagyok, kimaradnak.
            "keep_paths": [
                "Documents/My Games/Crysis/game.cfg",
                "Documents/My Games/Crysis/Profiles",
            ],
        },
    },
}


def profile_choices() -> list[tuple[str, str]]:
    """(azonosító, felirat) párok a felületnek."""

    return [(profile_id, profile["label"]) for profile_id, profile in PROFILES.items()]


def disc_executable_for_profile(profile_id: str | None) -> str:
    """A profil szerint lemezről futó játék indítófájlja a lemezen (üres, ha nem ilyen)."""

    return str((PROFILES.get(profile_id or "") or {}).get("disc_executable") or "")


def settings_for_profile(profile_id: str | None) -> dict:
    """A profil beállításainak másolata (a játék saját példánya)."""

    profile = PROFILES.get(profile_id or DEFAULT_PROFILE_ID, PROFILES[DEFAULT_PROFILE_ID])
    settings = copy.deepcopy(profile["settings"])
    settings["profile"] = profile_id if profile_id in PROFILES else DEFAULT_PROFILE_ID

    return settings


def save_locations_for_profile(profile_id: str | None) -> dict[str, list[str]]:
    """A profil ismert mentés- és beállításhelyei: {"saves": [...], "config": [...]}."""

    saves = (PROFILES.get(profile_id or "") or {}).get("saves") or {}
    return {kind: list(saves.get(kind) or []) for kind in ("saves", "config")}


def suggest_profile(*texts: str) -> str:
    """A játék nevéből / fájlnevéből tippel profilt; nincs találat esetén az alapértelmezett."""

    haystack = " ".join(texts).lower()
    # Szóközök, kötőjelek nélkül is: a "HarryPotter1.exe" is illeszkedjen a "harry potter"-re.
    compact = re.sub(r"[^0-9a-záéíóöőúüű]", "", haystack)

    for profile_id, profile in PROFILES.items():
        for keyword in profile["match"]:
            if keyword in haystack or re.sub(r"[^0-9a-záéíóöőúüű]", "", keyword) in compact:
                return profile_id

    return DEFAULT_PROFILE_ID

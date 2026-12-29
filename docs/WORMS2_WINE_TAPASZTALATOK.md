# Worms 2 – Wine-tapasztalatok

Tesztelve: 2026-11-19, Lenovo ThinkPad E16 G2, Debian Trixie, KDE Plasma (Wayland),
a rendszer Wine-ja (Debian `wine-10.0`). Eredmény: teljes képernyő, jó színek,
stabil 60 fps, zene és hangeffektek mennek.

## Ami nem működik

- **A CD `Setup.now.exe`-je** csak egy Flash/Shockwave-alapú autorun-menü. Elindítja a
  Shockwave Player telepítőjét (`data.now/sw/SWsetup.exe`), aminek az ablaka Wine alatt
  használhatatlan. A játékhoz nem kell, ki kell hagyni.
- **Csak a CD-s alapjáték:** a 8 bites (palettás) DirectDraw teljes képernyős módját a Wine
  Waylanden nem tudja kezelni. A videó és a játék kicsi négyzetben jelenik meg a bal felső
  sarokban, rossz színekkel, gyakran feketén.
- **„Unable to start CD Player”:** a zene CD-audio sávként van a lemezen. Egy `.iso` fájl
  csak az adatsávot tárolja, így ebben nincs zene.

## Ami működik

1. Az alapjáték telepítése közvetlenül az InstallShield-telepítővel (a prefix: `wineprefixes/worms2`):

   ```bash
   WINEPREFIX=.../wineprefixes/worms2 wine "/media/<user>/<CD>/AUTORUN/GAME/SETUP.EXE"
   ```

   Célmappa: `C:\Team17\Worms2`.

2. A **Worms2 Plus 1.7.1** (közösségi csomag, Inno Setup) telepítése **ugyanabba a prefixbe**.
   Ez patch: a meglévő telepítést keresi, üres prefixben nincs mit kiválasztani. Amit hoz:
   - cnc-ddraw (`ddraw.dll` + `ddraw.ini`): skálázás, palettakezelés,
   - `Music/` (ogg/flac) + `winmm.dll`-wrapper: a CD-zene fájlból szól,
   - wkReSolution: a pálya a kijelző natív felbontásán jelenik meg,
   - hálózati, DirectPlay- és IPX-javítások, valamint .NET-es segédprogramok (`start.exe`, `settings.exe` …).

3. **Wine Mono** a Plus .NET-es segédprogramjaihoz (a telepítő végén „Wine Mono is not
   installed” jelenik meg nélküle). A Wine 10.0-hoz a 9.4.0 való:

   ```bash
   WINEPREFIX=.../wineprefixes/worms2 wine msiexec /i wine-mono-9.4.0-x86.msi /qn
   ```

4. Indítás a játék mappájából, a mappában lévő DLL-ekkel:

   ```bash
   cd .../drive_c/Team17/Worms2 && \
   WINEPREFIX=.../wineprefixes/worms2 WINEDLLOVERRIDES="ddraw,winmm,dsound,wsock32=n,b" wine frontend.exe
   ```

A launcherben ezt a `worms2` profil állítja be (`apps/core/wine_profiles.py`).

## ISO-ból telepítés a launcherrel

Telepítéskor elég az ISO-t kiválasztani. A telepítőkereső (`find_installer`,
`apps/core/iso_mount.py`) a Flash-menüt magától megkerüli:

1. a profil `installer` kulcsa (Worms 2: `AUTORUN/GAME/SETUP.EXE`),
2. a „Setup.Now” menü `Now.ini` fájljának `[Setup] EXE=` sora (profil nélkül is ide jut),
3. az `autorun.inf` `open=` sora, ha az nem Flash/Shockwave-menü (`*.now.exe`, `SWFLASH.OCX`),
4. menü esetén az almappák InstallShield-telepítője (`setup.exe` a `data1.cab` /
   `_inst32i.ex_` mellett). A lemez gyökerében lévő `SETUP.EXE` ugyanis a menü saját
   (Visual Basic-es) telepítője, nem a játéké.

A teljes telepítés ezután magától megy végig:

- **Wine Mono:** a profil `wine_mono: True` kulcsa miatt a prefix létrehozásakor települ.
  A verziót a használt Wine `appwiz.cpl` fájljából olvassa ki (rendszer-Wine 10.0 → 9.4.0,
  10.8-staging → 10.0.0), és a `~/.cache/wine` mappába tölti le, amit a Wine is használ
  (`apps/core/wine_mono.py`).
- **Worms2 Plus:** a profil `addons` kulcsa alapján az alapjáték után a launcher az ISO
  mappájában keresi a `Worms2_Plus*.exe` fájlt, és rákérdez, hogy telepítse-e. Ha nincs
  ott, tallózni lehet (`apps/core/game_addons.py`). A Plus telepítője magától megtalálja a
  `C:\Team17\Worms2` mappát.

Érdemes tehát a Plus telepítőjét az ISO mellé tenni (pl. `~/Games/Worms2/`).

## Megjegyzések

- **Üres sáv a képernyő alján meccs közben: nem megjelenítési hiba.** A Plus wkReSolution-modulja
  (`ReSolution.ini` → `[Zooming] Enable=1, UseMouseWheel=1`) egérgörgővel / touchpaden két ujjal
  zoomol. Kifelé zoomolva a véges magasságú pálya alatt üres terület marad. Befelé görgetve
  megszűnik. (2026-11-19-én ezt először Wayland/XWayland-hibának, majd több kijelzős gondnak
  néztük; a Wine Wayland-driver és a gamescope nem segített, utóbbi rosszabb is volt: ablakban
  futott, és kilépéskor nem tért vissza.)
- X11 alatt a `frontend.exe` menüablaka a bal felső sarokba kerül (a program maga teszi oda);
  Waylanden nem. Ha zavar, egy KWin-ablakszabály középre teheti.

- A konzolon megjelenő `err:ole`, `err:setupapi`, `err:dplay` sorok és az `fkWorm2NAT`
  indulási naplója ártalmatlan.
- A launcher új prefixnél a Wine Monót kihagyja (`WINEDLLOVERRIDES=mscoree,mshtml=`), ezért
  egy új gépen azt kézzel kell pótolni.
- Nem ellenőriztük, hogy a Plus után kell-e még a felcsatolt CD/ISO.

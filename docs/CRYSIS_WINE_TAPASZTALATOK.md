# Crysis Wine alatt – tapasztalatok (2026-11-12/13)

Összefoglaló a Crysis (2007) Linuxon, Wine alatt történő futtatásáról: mi működött, mi
nem, és miért. Az a cél, hogy a Lenovo LOQ-n folytatható legyen a teszt, és a tanulságok
bekerüljenek a Retro-Game-Launcher Crysis-profiljába.

---

## 1. Háttér

| Gép | GPU | Eredmény |
|---|---|---|
| **Lenovo LOQ 83DX** (2026-11-12) | AMD Phoenix3 iGPU + NVIDIA RTX 4050 (hibrid) | ❌ Nem indult, se a saját programmal, se Lutrisszal |
| **Lenovo LOQ 83DX** (2026-11-13, `tools/crysis-wine-teszt.sh`) | ugyanaz | ✅ **Működik** `GPU=amd` (RADV Phoenix) és `GPU=nvidia` (RTX 4050, 550.163.01, PRIME offload) mellett is: 1920×1080, magas beállítások, DXVK 2.6.2, Wayland |

> **LOQ-eredmény (2026-11-13):** a ThinkPad receptje (2. pont) szó szerint működik a LOQ-n is, a
> hibrid grafika és a Zen 4 nem akadály. A korábbi hiba tehát a telepítésből, az indítófájlból
> vagy a DXVK hiányából adódott. A szkript a Wine-t és a DXVK-t magától tölti le a
> `~/Games/runners/` mappába, Lutris nem kell. A VC++ telepítő ablakai itt rendben voltak
> (semmi nem lógott ki), a 3.3 pont kerülőútja gépfüggően kellhet. A ThinkPadon Wayland és
> X11 alatt is kell (3.3).
| **Lenovo LOQ 83DX** (2026-12-15, umu-launcher) | ugyanaz | ✅ UMU-Protonnal, beállítás nélkül eljutott a főmenüig (`~/Games/umu-crysis`), lásd `UMU_TAPASZTALATOK.md` |
| **Lenovo ThinkPad** (2026-11-13) | csak AMD Radeon 680M (Rembrandt) | ✅ Tisztán Wine-nal hibátlanul fut |

A ThinkPad közös adatai: Debian 13 (trixie), kernel 6.12, KDE Plasma **Wayland**, Mesa 25.0.7
(RADV), rendszer-Wine: Debian `wine-10.0`, kijelző: 1920×1200.

Kérdés: a LOQ hibrid grafikája okozza a hibát, vagy valami más? → A ThinkPad-teszt alapján
**a játék, a telepítő és a Wine-recept rendben van**, a LOQ-s hibát valószínűleg a
telepítés közben beragadó VC++ telepítők, a hibás indítófájl és/vagy a hibrid grafika okozta
(lásd 8. pont).

---

## 2. A működő recept (ThinkPad)

| Beállítás | Érték |
|---|---|
| Wine | **10.8-staging** (Kron4ek/Wine-Builds, `wine-10.8-staging-amd64`) |
| Prefix | `~/Games/crysis`, **win64** |
| Windows-verzió | **Windows XP 64** (`winecfg -v winxp64`) → a játék D3D9 módban fut |
| Esync / Fsync | **kikapcsolva** (`WINEESYNC=0`, `WINEFSYNC=0`) – a telepítőnél is kell! |
| DXVK | **2.6.2** (a Lutris runtime-jából, symlinkkel a prefixbe) |
| `dxvk.conf` | `drive_c/dxvk.conf`: `d3d9.maxAvailableMemory = 8192`, a `DXVK_CONFIG_FILE` mutat rá |
| Környezet | `SDL_VIDEODRIVER=x11`, `WINE_LARGE_ADDRESS_AWARE=1` |
| Futtatandó fájl | **`Bin64/Crysis.exe`** (Wine 10.8-cal; lásd 5. pont) |
| Felbontás | **a kijelző natív felbontása** (`game.cfg`; lásd 6. pont) |
| VC++ | 2005 SP1 + 2013 (x86 és x64), a játék telepítőjéből |

Ezzel a beállítással a játék menüje és a játékmenet is rendben működik.

---

## 3. Telepítés – tapasztalatok

### 3.1 A forrás

- ISO: `crysis.iso` (7,2 GB) a `BACKUP` lemezen (`/media/szaboger/BACKUP/Játékok/Crysis/`),
  bemásolva a projekt `Games/` mappájába (gitignore-olt).
- Felcsatolás sudo nélkül: `fuseiso Games/crysis.iso dev-data/iso-mnt/crysis`
  (leválasztás: `fusermount -u …`).
- Tartalma: `setup.exe` (Inno Setup, 32 bites) + `setup-1..4.bin`.
- A telepített játék helye a prefixben: `drive_c/Program Files (x86)/Crytek/Crysis/`.

### 3.2 A Lutris telepítővarázsló nem használható

- A Debian 13 `lutris` csomagja (0.5.19-2) **„not supported”**: a runner- és DXVK-letöltés
  akadozhat. Helyette a GitHub-os `.deb` kell (`lutris_0.5.22_all.deb`, ez a rendszer
  meghajtóit használja, nem a flatpak).
- A Lutris 0.5.22 **alapértelmezett Wine-ja a dw-proton**, a varázsló nem kérdez rá. Előtte a
  *Preferences → Runners → Wine → Wine version* alatt át kell állítani, különben a prefixet egy
  újabb Wine hozza létre.
- **A varázslóban a `setup.exe` azonnal kilép 256-os kóddal**, és a Lutris megszakítja a
  telepítést. Ugyanez a `setup.exe`, ugyanazzal a Wine-nal és prefixszel, de
  `WINEESYNC=0 WINEFSYNC=0` mellett közvetlenül elindul. Valószínű ok: a varázsló a globális
  alapértékekkel (bekapcsolt Esync/Fsync) fut. Ezt a varázslóban nem lehet játékonként
  átállítani, csak globálisan a Wine runner beállításainál.
- **VIGYÁZAT: a Lutris bezáráskor „visszacsinálja” a félbehagyott telepítést, és törli a
  telepítési mappát** (`installer/interpreter.py` → `revert()`). Nálunk a teljes, időközben
  kézzel feltelepített prefix a Lomtárba került, onnan állítottuk vissza. Ha a Lutrisban
  nyitva van egy megszakadt telepítés, azt nem szabad bezárni, amíg a prefix kell.

### 3.3 Visual C++ csomagok – itt akadt el a LOQ-n is

A telepítő végén 4 jelölőnégyzet van: VC++ 2005 SP1 x86/x64, VC++ 2013 x86/x64.

- A 2005 SP1 gond nélkül felment.
- A **2013-as telepítők (WiX Burn) „Setup Successful” után nem lépnek ki**, és a Crysis
  telepítője a végtelenségig várakozik rájuk. Ezért „nem fejeződik be” a telepítés.
- A VC++ 2013 ablaka túl kicsi, a *Close* gomb kilóg belőle, és átméretezni sem lehet.
  **Nem Wayland-specifikus:** a ThinkPadon X11 alatt is ugyanígy hibás (lásd lent).

**X11-teszt a ThinkPadon (2026-11-15):** KDE Plasma **X11**, 1920×1200, 96 DPI, egy üres
prefixben a winetricks-gyorsítótárból indított `vcrun2013/vcredist_x86.exe`-vel.

| Wine | Windows-mód | Ablak | Eredmény |
|---|---|---|---|
| Debian `wine-10.0` | alap (Win10) | 375×325 | ❌ a cím, a licencszöveg és az *Install* gomb levágva, *Close* nem látszik |
| `wine-10.8-staging` (Kron4ek) | alap | 375×325 | ❌ ugyanígy |
| `wine-10.8-staging` (Kron4ek) | `winxp64` (mint a teszt szkriptben) | 375×325 | ❌ ugyanígy |

- Az ablak méretét a telepítő rögzíti (`WM_NORMAL_HINTS`: a minimum és a maximum is
  375×325), ezért az ablakkezelő sem tudja megnagyobbítani. A hibát nem az XWayland, a
  képarány vagy a GPU okozza (a ThinkPad csak AMD-s), és a Wine-verzió sem.
- A LOQ-n ugyanez az ablak rendben volt. Ott a betűtípus vagy a DPI lehet más (feltételezés,
  nincs ellenőrizve): ezen a gépen a `fc-match "Segoe UI"` a Cantarellt adja. A LOQ-n
  összehasonlításnak: `xdpyinfo | grep resolution`, `fc-match "Segoe UI"`, és a futó telepítő
  ablakmérete `xwininfo`-val.
- A Wine figyelmen kívül hagyja a szintetikus billentyűleütést (`xdotool key`).
- **Megoldás:** az ablak bezárása a címsorból (`xdotool windowclose <id>`), majd a beragadt
  `vcredist_x86.exe` / `vcredist_x64.exe` folyamatok leállítása. A DLL-ek ekkor már a helyükön
  vannak. Utána a Crysis telepítője továbblép a következő csomagra.
- Alternatíva: a jelölőnégyzeteket kihagyni, és winetricks-szel feltenni: `vcrun2005`,
  `vcrun2013`.

---

## 4. DXVK

- A Lutris a prefix létrehozásakor **symlinkekkel** teszi be a DXVK-t
  (`system32/*.dll → ~/.local/share/lutris/runtime/dxvk/v2.6.2/x64/…`, `syswow64 → x32`).
  Ezért a `~/.local/share/lutris` mappát nem szabad törölni, amíg a prefix kell.
- Kell hozzá: `WINEDLLOVERRIDES="d3d9,d3d10core,d3d11,dxgi=n,b"`.
- A `dxvk.conf` csak akkor érvényes, ha a játék munkakönyvtárában van, vagy ha a
  `DXVK_CONFIG_FILE` megadja. A napló jelzi: `Found config file: …/drive_c/dxvk.conf`.
- `DXVK_HUD=devinfo,fps,api`: a bal felső sarokban kiírja a GPU-t, az API-t és az FPS-t.
  A LOQ-n ebből látszik, melyik GPU fut.

---

## 5. `Crysis.exe` vs. `Crysis64.exe` – Wine-verziófüggő!

A `Bin64/Crysis.exe` **32 bites indítóprogram** (PE32, i386), ami a valódi 64 bites
`Bin64/Crysis64.exe`-t indítja el.

| | Wine 10.8-staging | dw-proton (Wine 11.0, CachyOS) |
|---|---|---|
| `Bin64/Crysis.exe` (indító) | ✅ működik | ❌ „Could not launch main application!” |
| `Bin64/Crysis64.exe` (közvetlenül) | ❌ fekete kép, kb. 1 mp múlva kilép (kód: 143) | ✅ működik |

- A „Could not launch main application!” üzenetet az indító írja ki, és a `Crysis64.exe`
  el sem indul. Valószínűleg ez volt a „régi ismerős” hiba is.
- A Wine 10.8 + `Crysis64.exe` esetén a játék saját naplója (`Game.log`) az
  „Initializing AI System” sornál ér véget (a játékosprofil betöltése előtt). Ezt nem
  nyomoztuk tovább.
- **Következmény:** nincs olyan indítási mód, ami mindkét Wine-nal működik. A futtatandó
  fájlnak a Wine-verzióhoz kell igazodnia.

---

**LOQ-teszt a rendszer Wine-jával (Debian 10.0, 2026-11-13):** a `Bin64/Crysis64.exe` egyszer
a főmenüig jutott, utána hétszer egymás után az `Initializing AI System` sornál állt meg
(kilépési kód 143, rögzített AMD GPU-val is; a profilmappa, az ISO-meghajtó és a GPU-felderítés
nem az ok). A `Bin64/Crysis.exe` 10.0-val némán kilép. A Wine 10.8-staging + `Bin64/Crysis.exe`
ugyanezen a prefixen elindult. A launcher ezért játékonként választható Wine-t kapott
(profil: `wine_runner`, a `~/Games/runners` alól), a Crysis-profil a 10.8-staging-et használja.

---

## 6. Wayland-tapasztalatok

- **Az egér elcsúszik, ha a játék nem natív felbontásban fut** (pl. 1024×768 egy 1920×1200-as
  kijelzőn). Waylandon a Wine nem vált igazi felbontást, csak skáláz, az egérkoordináták
  pedig nem követik a skálázást. Megoldás: a játék felbontása = a kijelző natív felbontása.
  A `game.cfg` helye:
  `drive_c/users/<felhasználó>/Documents/My Games/Crysis/game.cfg` → `r_Width`, `r_Height`.
  (A Crysis első indításkor 1024×768-at állít be.)
- A VC++ 2013 telepítő levágott ablaka nem Wayland-hiba: X11 alatt is ugyanígy jelentkezik
  (lásd 3.3). A Wine DPI-értéke a `winecfg` → Grafika fülön állítható.
- `xdotool` és `import` (ImageMagick) XWaylandon a Wine-ablakokkal működik, ablakok
  azonosítására és képernyőkép készítésére használható.

---

## 7. Egyéb megfigyelések

- **A ThinkPadon fent van a teljes NVIDIA-driver (550.163), pedig nincs NVIDIA kártya.**
  (Az apt napló szerint 2025-10-23-án került fel egy `apt install nvidia-smi` paranccsal.)
  - Következmény: a Vulkan-betöltő induláskor hibát ír (`Could not get 'vkCreateInstance' …
    libGLX_nvidia.so.0`), de kihagyja az NVIDIA-illesztőt, és a RADV-t használja. Működést
    nem befolyásol.
  - `VK_DRIVER_FILES=/usr/share/vulkan/icd.d/radeon_icd.json` mellett meg sem próbálja.
  - Teendő később: a teljes NVIDIA-csomagsor eltávolítása a ThinkPadról (a DKMS-modul minden
    kernelfrissítéskor újrafordul).
- A `game-check.sh` minden gépen ellenőrzi és telepíti az NVIDIA-csomagokat, NVIDIA GPU
  nélküli gépen is. Ezt GPU-felismeréshez kellene kötni.
- A **dw-proton** Wine-ja közvetlenül, a Proton-indító nélkül is fut (`files/bin/wine`).
  Közben ártalmatlan `libvkd3d-*.dll … not found` hibákat ír (a Proton saját `wined3d.dll`-je
  miatt). Ezeket a DXVK miatt nem kell figyelembe venni.
- Wine 11: „server-side synchronization”. Az NTSync (`/dev/ntsync`) ezen a kernelen nem
  elérhető, így a sync viselkedése megegyezik a 10.8 Esync/Fsync nélküli módjával.
- A Wine-prefixet egy újabb Wine visszafordíthatatlanul frissíti. Más Wine-verzió
  kipróbálásához érdemes külön prefixet használni: a Windows-részt (~1 GB) másolni, a
  játékmappát symlinkkel bekötni. Így készült a `~/Games/crysis-dwproton` (törölhető).
- A `winemenubuilder.exe` hibaüzenete szándékos (letiltottuk, hogy ne kerüljenek
  menübejegyzések a KDE-menübe).
- A Crysis kilépéskor `1`-es (10.8) vagy `0`-s (dw-proton) kóddal áll le. Mindkettő normális.

---

## 8. Mi okozhatta a LOQ-s hibát? (gyanúsítottak)

1. **Beragadó VC++ 2013 telepítők** → a telepítés nem fejeződött be (3.3).
2. **A Lutris varázsló Esync/Fsync-kel futtatja a telepítőt** → `setup.exe` 256-tal kilép (3.2).
3. **Rossz indítófájl az adott Wine-hoz** → „Could not launch main application!” (5).
4. **A Retro-Game-Launcher Crysis-profiljának `prime_offload: True` beállítása** →
   `__GLX_VENDOR_LIBRARY_NAME=nvidia` stb. Ha a PRIME nem jól működik a LOQ-n, ez önmagában
   elronthatja az indítást.
5. **Nem natív felbontás Waylandon** (a profilban `1920x1080`) → elcsúszó egér, ami
   használhatatlannak tűnhet (6).
6. **A DXVK hiánya**: a saját programunk létrehozza a `dxvk.conf` fájlt, de a DXVK-t nem
   telepíti, így a játék a Wine OpenGL-es wined3d-jén fut (4).

---

## 9. Tesztszkript: `tools/crysis-wine-teszt.sh`

Lutris és Retro-Game-Launcher nélkül telepít és indít, mindkét gépen ugyanúgy.

```bash
# Telepítés (új prefix: win64, winxp64, dxvk.conf, DXVK, Esync/Fsync nélkül)
tools/crysis-wine-teszt.sh install /utvonal/a/felcsatolt/iso/setup.exe

# Indítás (alap: Wine 10.8-staging, ~/Games/crysis, Bin64/Crysis.exe)
tools/crysis-wine-teszt.sh

# GPU kiválasztása (LOQ): AMD iGPU, illetve NVIDIA PRIME offloaddal
GPU=amd tools/crysis-wine-teszt.sh
GPU=nvidia tools/crysis-wine-teszt.sh

# Másik Wine, külön prefixben, a 64 bites exe közvetlenül
EXE=Crysis64.exe WINE_VER=dw-proton-x86_64 PREFIX=~/Games/crysis-dwproton tools/crysis-wine-teszt.sh

# DXVK nélkül / 32 bites változat
NO_DXVK=1 tools/crysis-wine-teszt.sh
tools/crysis-wine-teszt.sh 32
```

- Napló: `<prefix>/crysis-teszt.log`, valamint a játék saját naplója: `…/Crysis/Game.log`
  és `LogBackups/`.
- Ha hiányzik a Wine 10.8-staging, a szkript kiírja a letöltő parancsot (Kron4ek, ~71 MB,
  a Lutris runner-mappájába kerül).
- A DXVK a Lutris runtime-jából jön (`~/.local/share/lutris/runtime/dxvk/v2.6.2`).
- Az `install` mód még nincs végigtesztelve (a ThinkPadon a prefix a Lutris + kézi
  telepítéssel készült).

---

## 10. Teendők

### LOQ (következő lépés)
1. A szkript átvitele, Wine 10.8-staging letöltése (ha kell), ISO felcsatolása.
2. `install` mód → a VC++ beragadásnál a 3.3 pont szerint.
3. `game.cfg`: natív felbontás.
4. `GPU=amd` → ha működik, `GPU=nvidia`. Ha az AMD megy, de az NVIDIA nem: a hibrid grafika
   a hibás.

### Retro-Game-Launcher Crysis-profil (`apps/core/wine_profiles.py`)
- [ ] `prime_offload` csak akkor legyen bekapcsolva, ha van NVIDIA GPU (vagy a felhasználó
      választhassa).
- [ ] A DXVK valóban települjön a prefixbe, és a `DXVK_CONFIG_FILE` mutasson a `dxvk.conf`
      fájlra.
- [ ] A felbontás alapértéke a kijelző natív felbontása legyen (most `1920x1080`).
- [ ] A futtatandó fájl a Wine-verziótól függjön (10.8: `Crysis.exe`, Wine 11/dw-proton:
      `Crysis64.exe`), és legyen állítható.
- [ ] A winetricks-listába kerüljön be a `vcrun2005` (most csak 2010–2015 van benne).
- [ ] A telepítés Esync/Fsync nélkül fusson, és kezelje a beragadó VC++ telepítőket.

### Egyéb
- [ ] `game-check.sh`: az NVIDIA-csomagokat csak NVIDIA GPU esetén ellenőrizze.
- [ ] ThinkPad: a feleslegesen fent lévő NVIDIA-driver eltávolítása.
- [ ] `main.py`: a ThinkPadon van egy nem commitolt változás, ami kiveszi a `--data` kapcsolót
      (`_apply_data_option`), és véletlen visszaállításnak tűnik. Commit előtt tisztázni kell.
- [ ] `~/Games/crysis-dwproton` tesztprefix törölhető (~1 GB).

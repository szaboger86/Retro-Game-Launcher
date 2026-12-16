# umu-launcher (UMU-Proton) – tapasztalatok és beépítés (2026-12-15)

A cél (lásd `STEAM_MINTA_TERV.md`): a Windows-os játékokhoz ne kelljen játékonként kitalálni
a Wine-beállításokat. A Steam ezt a Protonnal, a Steam Linux Runtime-mal és a játékonkénti
javításokkal (protonfixes) oldja meg. A **umu-launcher** ezt a hármat Steam nélkül is elérhetővé
teszi, ezért az RGL a Windows-os játékokat alapból ezzel indítja.

---

## 1. Telepítés (Lenovo LOQ, Debian 13)

| | |
|---|---|
| Csomag | `python3-umu-launcher 1.4.4-1`, a GitHub-kiadás `.deb`-je (a Debian tárolóiban **nincs** benne) |
| Parancs | `/usr/bin/umu-run` |
| Proton | `UMU-Proton-11.0-2e` – a umu az első indításkor tölti le a `~/.local/share/Steam/compatibilitytools.d/` alá |
| Runtime | `steamrt4` – szintén az első indításkor tölti le a `~/.local/share/umu/` alá |

### 1.1 A pyzstd-hiba

A csomag a saját `pyzstd`-jét is magával hozza (`umu/_vendor/pyzstd`), de az Python 3.11-re
készült, a Debian 13 Pythonja viszont 3.13. Emiatt a `umu-run` már induláskor hibával áll le.

Megoldás:

```bash
sudo apt install python3-pyzstd
sudo mv /usr/lib/python3/dist-packages/umu/_vendor/pyzstd \
        /usr/lib/python3/dist-packages/umu/_vendor/pyzstd.off
```

Így a rendszer `python3-pyzstd` csomagja töltődik be helyette. Az RGL a `umu-run --version`
paranccsal ellenőrzi, hogy a umu működik-e. Ha a hibaüzenetben a „zstd” szó szerepel, ezt a
megoldást írja ki (`apps/core/umu.py`, `PYZSTD_HINT`).

> A csomag frissítése visszahozhatja a beépített pyzstd-t. Ha a umu-s játékok nem indulnak,
> először ezt érdemes megnézni.

---

## 2. Kézi teszt: Crysis

- A prefix `~/Games/umu-crysis` volt, a umu az alapértelmezett UMU-Protonnal futott.
- A játék **eljutott a főmenüig**. A játékmenetet ezzel még nem teszteltük.
- A Wine-os recepthez képest (`CRYSIS_WINE_TAPASZTALATOK.md`: Wine 10.8-staging, DXVK kézzel,
  esync/fsync ki, winxp64) itt semmit nem kellett beállítani: a DXVK-t a Proton hozza.
- A umu-adatbázisban a Crysis azonosítója `umu-17300`. A Proton ehhez nem ad külön
  javítást (protonfixes), tehát a sima Proton is elég.

### Első teszt az RGL-ből (2026-12-16, `dev-data`)

- Telepítés ISO-ról, umu-val: a prefix Proton-prefix lett (`UMU-Proton-11.0`, GAMEID `umu-17300`),
  a `vcrun2005` / `vcrun2013` hibátlanul felment, a `dxvk`-t a Proton miatt kihagyta.
- A prefix létrehozásának napló szerinti `kilépési kód: 1` + „ShellExecuteEx hiba: Fájl nem
  található” **ártalmatlan**: a `umu-run ""` üres programot kap. A prefix ettől elkészül.
  Az `amdxcffx64.dll` másolási hibája szintén ártalmatlan.
- A profil `Bin64/Crysis.exe` indítója (crackkel is) **„Could not launch main application!”**
  hibát adott: ugyanaz, mint a Wine 11-es dw-protonnál (`CRYSIS_WINE_TAPASZTALATOK.md`, 5.).
  Ugyanez jó munkakönyvtárral (`Bin64`) is: a `Game.log` el sem indul.
- A `Bin64/Crysis64.exe` közvetlenül **egyszer** eljutott a főmenüig, utána minden indítás
  (13 próba) az `Initializing AI System` sornál állt le, 143-as kóddal. Ugyanez a minta, mint a
  2026-11-13-i LOQ-teszten a Debian Wine 10.0-val (`CRYSIS_WINE_TAPASZTALATOK.md`, 5.).
- **Az ok (PROTON_LOG=1, +seh):** a `CrySystem.dll` egy `atof` után `EXCEPTION_FLT_INEXACT_RESULT`
  (`c000008f`) kivételt kap, mert az `mxcsr` `0x1fa0` helyett `0x0120`: a lebegőpontos kivételek
  maszkja le van véve, így a hétköznapi kerekítés is összeomlást okoz. Az `mxcsr` a
  `CryNetwork` és az összeomlás között változik meg. Közvetlenül előtte töltődik be és távozik a
  `Bin64/b64.dll` (obfuszkált, registry-t író DLL, valószínűleg a másolásvédelem része).
  A játék saját `sys_float_exceptions` kapcsolója alapból 0 (mindent maszkol), tehát nem ez okozza.
- **Nem segített:** `Shaders`, `game.cfg`, `Profiles` vagy az egész `My Games/Crysis` félretétele;
  a sync-kikapcsolás nélkül; `WINE_CPU_TOPOLOGY=4`; `system.cfg`-ben `sys_float_exceptions = 0`;
  a dw-proton 11.0-14 (`PROTONPATH`) a UMU-Proton helyett.
- **Következtetés:** a crackelt `Crysis.exe` indító megkerüli a másolásvédelmet, de Proton alatt
  nem indul; a `Crysis64.exe` elindul, de a védelem elrontja az `mxcsr`-t. A LOQ-n eddig
  egyedül a Wine 10.8-staging + `Bin64/Crysis.exe` működött.
- **Döntés:** a Crysis-profil `"umu": False`, a játék a Wine 10.8-staging-gel fut tovább.

---

## 3. Mérések egy ideiglenes prefixszel (2026-12-15)

| Művelet | Eredmény |
|---|---|
| `WINEPREFIX=… umu-run ""` | Kb. 3 mp alatt kész prefix. A kilépési kód **1** („a fájl nem található”), de a prefix létrejön. |
| `umu-run reg add …` | Működik, kb. 3 mp. |
| `umu-run winecfg -v winxp64` | Működik, a `system.reg`-ben „Microsoft Windows XP 64” lesz. |
| `umu-run explorer /desktop=…,1024x768 notepad` | Elindul (virtuális asztal). |
| A Proton saját `files/bin/wineserver -k`-ja a konténeren **kívülről** | Leállítja a umu alatt futó programot. |
| `/proc/<pid>/environ` | A konténerben futó folyamatok látszanak, `WINEPREFIX=<prefix>/pfx/` értékkel. A `pfx` a prefixre mutató link, így a meglévő prefixfigyelés változtatás nélkül működik. |
| `umu-run winetricks <komponens>` | A umu a Proton saját winetricks-ét futtatja, és maga adja hozzá a `-q` kapcsolót. A `-q`-t nem szabad átadni, mert a umu nem fogadja el komponensnévként. |
| Felhasználói mappa | `drive_c/users/steamuser`, és a Linuxos felhasználónév erre mutató link. A meglévő kód így megtalálja. |

---

## 4. Hogyan működik az RGL-ben

### 4.1 Mikor fut egy játék umu-val? (`wine_settings.uses_umu`)

1. Ha a játék vagy a profil `umu` kulcsa `False`, akkor **Wine**-nal fut. Ez a kivétel azokra a
   játékokra, amelyek Protonnal nem mennek.
2. Ha a prefix már létezik, az dönt, hogy mi hozta létre:
   - a Proton-prefix (benne a `pfx` link és a `version` fájl) umu-val fut;
   - a **Wine-nal készült prefix Wine-nal fut tovább**, mert a Proton az első indításkor
     átalakítaná. Csak akkor fut umu-val, ha a `umu` kulcs kifejezetten `True`.
3. Új prefixnél a játék **Wine-nal fut**. A umu opcionális: csak a `umu: True` kéri (profilban,
   vagy a Wine-beállításokban a Futtató = „umu (Proton)”), telepítés előtt.

> **2026-12-16 óta a umu opcionális.** Eredetileg az új játékok alapból umu-val indultak. A
> gyűjtemény viszont főleg régi, DirectDraw-os / 32 bites játék (DCCD002, Red Alert 2, Worms2,
> Harry Potter), ezeknél a Proton nem segít (a prefixe mindig 64 bites, a cnc-ddraw a kulcs), a
> Crysis pedig vele nem is indult (2.). A umu a D3D9-es vagy újabb játékoknál hozhat valamit
> (pl. NFS Underground 2, Harry Potter 5).

Ha egy umu-s játéknál (Proton-prefixnél vagy `umu: True` mellett) a umu nem működik, a játék
nem indul el, és hibaüzenetet kapsz. A rendszer Wine-ja ilyenkor nem veszi át, mert a
Proton-prefixet elronthatná.

### 4.2 Mit csinál umu alatt a launcher?

| Lépés | Wine | umu |
|---|---|---|
| Prefix létrehozása | `wineboot --init` (+ `WINEARCH`) | `umu-run ""` (mindig 64 bites prefix) |
| Windows-verzió | `wine winecfg -v` | `umu-run winecfg -v`; az általános profil Windows 7-ét kihagyja, a Proton alapértéke (Windows 10) marad |
| Registry | `wine reg add` | `umu-run reg add` |
| Winetricks | rendszer-`winetricks -q` | `umu-run winetricks`, a `dxvk`/`vkd3d` kimarad (a Proton tartalmazza) |
| Wine Mono | külön letöltés és telepítés | kimarad (a Proton a prefixszel együtt telepíti) |
| Indítás | `wine` / `wine explorer /desktop=…` | `umu-run` / `umu-run explorer /desktop=…` |
| gamescope | `sh -c 'wine "$1"; wineserver -k'` | `sh -c 'umu-run "$1"; wineserver -k'` |
| `wineserver -w` / `-k` | a Wine-é | a Proton `files/bin` mappája a PATH elején |
| Esync/Fsync kikapcsolása | `WINEESYNC=0`, `WINEFSYNC=0` | ezek mellett `PROTON_NO_ESYNC/FSYNC/NTSYNC=1` is |
| Profil Wine-verziója (`wine_runner`) | használja | nem számít, letöltést sem kér |

A gamescope és a cnc-ddraw, a KDE-ablakszabály, a `config_values`, a `files`, a mentések és az
ISO-meghajtó (R:) ugyanúgy működik, mert ezek a prefix fájljain dolgoznak.

### 4.3 GAMEID és protonfixes (`umu.lookup_game_id`)

- A forrás a legfrissebb Proton `protonfixes/umu-database.csv` fájlja.
- A keresés sorrendje:
  1. az indítófájl (az `EXE_STRINGS` oszlop, pl. `speed2.exe` → `umu-nfsu2`);
  2. a játék neve, kis- és nagybetű, írásjelek és ®/™ nélkül (pl. `Crysis` → `umu-17300`).
- Ha nincs találat, `umu-default` lesz (javítás nélküli Proton). A `STORE` értéke mindig `none`.
- Kézzel is megadható a Tulajdonságok → Wine-beállítások → „umu GAMEID” mezőben. Üresen hagyva
  a mező halványan mutatja, mit talált a launcher.

### 4.4 Proton-verzió

Alapból a umu dönti el, és frissíti is (`PROTONPATH` nélkül), ahogy a Steam. Ha egy játéknak
egy adott Proton kell, a `umu_proton` kulccsal rögzíthető (mappanév vagy útvonal). Erre eddig
nem volt szükség.

### 4.5 Felület

- **Tulajdonságok → Wine-beállítások → Futtató:** Automatikus / umu (Proton) / Wine. A
  súgószövegből (tooltip) az is kiderül, hogy a játék most mivel fut.
- **Wine-prefixek oldal:** a Proton-prefixek mellett „Proton (umu)” megjegyzés áll. A winecfg,
  a regedit és a winetricks ezeknél umu-n át nyílik meg, `PROTON_VERB=runinprefix` módban, így
  akkor is elindulnak, ha a játék épp fut.

### 4.6 Érintett fájlok

`apps/core/umu.py` (új), `apps/core/wine_settings.py`, `apps/core/wine_prefixes.py`,
`apps/core/wine_game_finder.py` (a Proton saját mappáinak kihagyása), `apps/core/wine_profiles.py`
(a kulcsok leírása), `apps/ui/wine_settings_editor.py`, `apps/ui/game_properties_dialog.py`,
`apps/ui/runner_dialog.py`, `apps/ui/main_window_parts/game_actions.py`.

---

## 5. Nyitott kérdések / teendők

- [ ] **Valódi játék teljes körben az RGL-ből:** a Crysis telepítése ISO-ról umu-val működik,
      az indítása nem megbízható (2026-12-16, lásd 2.).
- [x] **Crysis-profil umu alatt:** nem megy, a profil `"umu": False` lett (2026-12-16, lásd 2.).
- [x] **32 bites profilok** (DCCD002, Harry Potter, Red Alert): a umu opcionális lett, ezek
      Wine-nal futnak tovább (2026-12-16).
- [ ] **Egy D3D9-es játék umu-val** (pl. NFS Underground 2, Harry Potter 5): megéri-e a Proton.
- [ ] **gamescope + umu** és a **virtuális asztal** megjelenése még nincs képernyőn ellenőrizve.
- [ ] **Első indítás új gépen:** a umu kb. 1 GB-ot tölt le (Proton + Runtime). A telepítőablak
      ezt kiírja, az időkorlát 1 óra.
- [ ] **Első lépések varázsló** (a umu opcionális, ezért nem sürgős): a umu-launcher nincs a
      Debian tárolóiban, ezért az apt-os telepítés nem jó rá. Ehhez letöltős telepítés vagy legalább egy útmutató kell (a pyzstd-javítással együtt).
- [ ] **A meglévő játékok átállítása:** a Wine-os prefixek szándékosan Wine-nal maradnak. Átállítani
      törléssel és újratelepítéssel lehet, vagy a Futtató = umu választással (ilyenkor a Proton
      átalakítja a prefixet, erre nincs teszt).

# Retro Game Launcher

Egyszerű, áttekinthető játékindító Linuxra: egy helyről indítja a DOS-os (DOSBox), a Windowsos (Wine) és a natív Linuxos játékaidat.

![A Retro Game Launcher főablaka, Miniatűr nézet](docs/images/miniatur-nezet.png)

**Verzió:** 0.6.1, fejlesztői (`dev`) ág · **Állapot:** korai, de már használható

A cél nem egy teljes Lutris-klón, hanem egy könnyen kezelhető, saját használatra kényelmes program. Amit ismer, azt magától beállítja, amit nem, arra rákérdez.

## Mit tud?

### Játéklista

- **Miniatűr nézet:** borítóképes kártyák, típus vagy kezdőbetű szerint csoportosítva, összecsukható csoportokkal.
- **Lista nézet:** rendezhető név és típus szerint, egyszerre több játék is kijelölhető.
- Sötét és világos téma, kikapcsolható ragyogó kijelöléssel.
- Borítóképek: néhány ismert játéké a programmal jön, a többihez saját kép adható meg.
- Játéknév, ikon, leírás és demó / teljes kiadás jelölése.
- A játéklista fájlba menthető és visszatölthető.

![Lista nézet](docs/images/lista-nezet.png)

### Játékok felvétele és indítása

- Varázsló az új játékokhoz: telepített játékhoz, telepítőhöz és ISO lemezképhez is.
- DOS-játékok felvétele egyszerre, egy egész gyűjtőmappából.
- **Támogatott játékok** ablak: a már kipróbált játékok és beállításaik, szerkeszthető listában.
- Menübejegyzés és asztali ikon készítése, a játék eltávolításakor ezek törlése.
- Az első indításkor varázsló segít a hiányzó programok telepítésében.

### Ismeretlen játék kipróbálása

**Eszközök → Játék kipróbálása...**: ISO, mappa vagy `.exe` megadása után a program megvizsgálja, külön Wine-prefixben telepíti és indítja. Kilépés után megkérdezi, működött-e; a játék csak akkor kerül a gyűjteménybe. Ha nem ment, kézzel választható próbák vannak (Windows-verzió, másik Wine, DirectX-kiegészítők, DXVK stb.).

### Windowsos játékok (Wine)

- Játékonként külön Wine-prefix, automatikus alapbeállításokkal.
- Kész profilok: Crysis, Worms 2, Command & Conquer: Red Alert, Harry Potter, DCCD002.
- Ha egy profil saját Wine-verziót kér, a program beszerzi. Játékonként bekapcsolható az umu-launcher (Proton) is.
- ISO lemezképek felcsatolása, több lemezes játékok kezelése.
- A Wine-prefixek kezelése a Beállításokban: winecfg, regedit, winetricks, törlés.
- Játékmentések és játékbeállítások biztonsági mentése.

### Hang és hibakeresés

- MIDI-zene FluidSynth-tel, állítható hangerővel és hangkészlettel.
- Hangkimenet felszabadítása, ha egy másik program foglalja.
- Külön napló a programnak és minden játéknak.
- Beépített, szerkeszthető súgó (F1).

## Követelmények

- Linux asztali környezet (a csomag Debian alapú rendszerre készül)
- Python 3.10 vagy újabb és PySide6

A játékokhoz, igény szerint:

| Program | Mire kell? |
|---|---|
| DOSBox | DOS-os játékok |
| Wine, winetricks | Windowsos játékok |
| fuseiso vagy udisks2 | ISO lemezképek felcsatolása |
| gamescope | régi, kis felbontású játékok skálázása |
| fluidsynth, fluid-soundfont-gm, alsa-utils | MIDI-zene |
| umu-launcher | Proton, főleg újabb játékokhoz ([tapasztalatok](docs/UMU_TAPASZTALATOK.md)) |

## Telepítés

### Debian-csomagból

A csomag a forráskódból építhető meg:

```bash
packaging/deb/build_deb.sh stable
```

```bash
sudo apt install ./build/retro-game-launcher.deb
```

A `preview` kapcsolóval előzetes csomag készül (`build/retro-game-launcher-preview.deb`), amely a stabil mellé telepíthető, és külön adatmappát használ.

### Futtatás forráskódból

A `build_venv.sh` létrehozza a virtuális környezetet, és telepíti a függőségeket:

```bash
./build_venv.sh
```

```bash
.venv/bin/python main.py
```

A forráskódból futó példány a projekt `dev-data/` mappáját használja, így nem keveredik a telepített program adataival. Más adatmappa a `--data` kapcsolóval adható meg.

## Használat

1. Kattints az **Új játék hozzáadása** gombra, és kövesd a varázslót.
2. Indítsd el a játékot dupla kattintással, vagy Lista nézetben az **Indítás** gombbal.
3. A beállításait jobb kattintással, a **Tulajdonságok...** menüpontban módosíthatod.

A nézet és a téma a **Fájl → Beállítások... → Megjelenés** oldalon állítható.

Az **Eltávolítás** gomb a kijelölt játékot veszi ki a listából. A teljes lista a **Fájl → Játéklista törlése...** menüpontban törölhető.

## Hol vannak az adatok?

A telepített program mindent a `~/.local/share/retro-game-launcher/` mappában tárol:

| Hely | Tartalom |
|---|---|
| `games.json` | a felvett játékok listája |
| `settings.json` | a program beállításai |
| `wineprefixes/` | a Windowsos játékok Wine-prefixei |
| `help/` | a súgó szerkeszthető témái |
| `logs/` | a program és a játékok naplói |

A menübejegyzések a `~/.local/share/applications/` mappába kerülnek.

**Fontos:** a **Fájl → Játéklista mentése...** a listát és a játékok beállításait menti, magukat a játékfájlokat nem. A visszatöltött lista akkor működik azonnal, ha a játékok ugyanazon az útvonalon vannak.

## A projekt felépítése

```text
Retro-Game-Launcher/
├── main.py              belépési pont
├── apps/core/           működés: játéklista, Wine, DOSBox, ISO, MIDI
├── apps/ui/             felület: főablak, varázslók, beállítások
├── cover/, icons/       a programmal szállított borítók és ikonok
├── packaging/           Debian-csomag készítése
└── docs/                tapasztalatok és tervek
```

## Dokumentáció

- [Jövőkép és fejlesztési tervek](docs/ROADMAP_UI_RUNTIME.md)
- [Crysis Wine alatt](docs/CRYSIS_WINE_TAPASZTALATOK.md)
- [Worms 2 Wine alatt](docs/WORMS2_WINE_TAPASZTALATOK.md)
- [GTA San Andreas Wine alatt](docs/GTA_SAN_ANDREAS_TAPASZTALATOK.md)
- [Melyik játék hol fut jobban: X11 vagy Wayland](docs/JATEKOK_X11_WAYLAND.md)
- [Verziózás és kiadási csatornák](docs/VERZIOZAS.md)

## AI-közreműködés

A kód nagy része AI (Claude) segítségével készült, emberi tervezés, irányítás és folyamatos ellenőrzés mellett. A funkcionalitásért és a projekt irányáért a szerző felel.

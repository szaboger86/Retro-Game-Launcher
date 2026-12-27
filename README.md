# Retro Game Launcher

Egyszerű, áttekinthető játékindító Linuxra: egy helyről indítja a DOS-os (DOSBox), a Windowsos (Wine) és a natív Linuxos játékaidat.

![A Retro Game Launcher főablaka, Miniatűr nézet](docs/images/miniatur-nezet.png)

**Verzió:** 0.4.0, stabil (`main`) ág · **Állapot:** korai, de már használható

A cél nem egy teljes Lutris-klón, hanem egy könnyen kezelhető, saját használatra kényelmes program. Amit ismer, azt magától beállítja, amit nem, arra rákérdez.

> A legújabb funkciók a `dev` ágon készülnek. Ez a leírás a `main` ágon lévő változatról szól.

## Mit tud?

### Játéklista

- **Miniatűr nézet** borítóképes kártyákkal és **Lista nézet** táblázattal.
- Sötét és világos téma.
- Játéknév, ikon, leírás és demó / teljes kiadás jelölése.
- A játéklista fájlba menthető és visszatölthető.

![Lista nézet](docs/images/lista-nezet.png)

### Játékok felvétele és indítása

- Varázsló az új játékokhoz: telepített játékhoz, telepítőhöz és ISO lemezképhez is.
- Menübejegyzés és asztali ikon készítése, a játék eltávolításakor ezek törlése.
- Az első indításkor varázsló segít a hiányzó programok telepítésében.

### Windowsos játékok (Wine)

- Játékonként külön Wine-prefix, automatikus alapbeállításokkal.
- Kész profilok: Crysis, Harry Potter, DCCD002.
- Ha egy profil saját Wine-verziót kér, a program beszerzi.
- ISO lemezképek felcsatolása.

### Hang és hibakeresés

- MIDI-zene FluidSynth-tel.
- A napló a programból megnyitható.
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
| fluidsynth, fluid-soundfont-gm | MIDI-zene |

## Telepítés

### Debian-csomagból

A csomag a forráskódból építhető meg:

```bash
packaging/deb/build_deb.sh
```

```bash
sudo apt install ./build/retro-game-launcher.deb
```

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

A menübejegyzések a `~/.local/share/applications/` mappába kerülnek.

**Fontos:** a **Fájl → Játéklista mentése...** a listát és a játékok beállításait menti, magukat a játékfájlokat nem. A visszatöltött lista akkor működik azonnal, ha a játékok ugyanazon az útvonalon vannak.

## A projekt felépítése

```text
Retro-Game-Launcher/
├── main.py              belépési pont
├── apps/core/           működés: játéklista, Wine, DOSBox, ISO, MIDI
├── apps/ui/             felület: főablak, varázslók, beállítások
├── packaging/           Debian-csomag készítése
└── docs/                tapasztalatok és tervek
```

## Dokumentáció

- [Jövőkép és fejlesztési tervek](docs/ROADMAP_UI_RUNTIME.md)
- [Crysis Wine alatt](docs/CRYSIS_WINE_TAPASZTALATOK.md)

## AI-közreműködés

A kód nagy része AI (Claude) segítségével készült, emberi tervezés, irányítás és folyamatos ellenőrzés mellett. A funkcionalitásért és a projekt irányáért a szerző felel.

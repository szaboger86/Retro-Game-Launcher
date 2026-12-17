# Melyik játék hol fut a legjobban? (X11 / Wayland)

Cél: nem játékonként optimalizálni, hanem kideríteni, melyik munkamenetben (KDE
Plasma X11 vagy Wayland) adja a játék a legjobb eredményt, és azt használni.
Gép: Lenovo ThinkPad, Debian Trixie, KDE Plasma, 1920x1200, Wine 10.0.

Jelölés: ✅ jó · ⚠️ megy, de hibával · ❌ nem megy · – nem próbáltuk

| Játék | Wayland | X11 | Legjobb | Megjegyzés |
|---|---|---|---|---|
| Crysis | ✅ | – | Wayland | DXVK, natív felbontás |
| Worms 2 (+ Worms2 Plus) | ✅ | ⚠️ | Wayland | X11-en a frontend.exe ablaka a bal felső sarokba kerül |
| Red Alert | ✅ | – | Wayland | cnc-ddraw + KDE-ablakszabály (teljes képernyő) |
| DCCD002 (menü) | ✅ | ⚠️ | Wayland | Waylanden gamescope nélkül, cnc-ddraw + KDE-ablakszabály; X11-en a felbontásváltás után elromlott az asztal, virtuális asztallal hibás |
| DCCD002 – Time Commando demó | ✅? | ✅ | Wayland? | gamescope-ban a sarokba kerül; gamescope nélkül (cnc-ddraw + KDE-szabály) ellenőrizendő |
| DCCD002 – Lords of the Realms 2 demó | ✅ | – | – | írható lemez (átfedés) + cnc-ddraw kell |
| Need for Speed Underground 2 | ❌ | – | – | a telepítő fekete, a gombjai nem működnek (vizsgálandó) |

## Tanulságok eddig

- **Waylanden** az XWayland nem vált felbontást: a kis felbontású régi játékokhoz
  skálázó kell (gamescope vagy cnc-ddraw), a teljes képernyőhöz sokszor KDE-ablakszabály.
- **X11-en** a Wine maga vált felbontást, így a régi, felbontást váltó programok
  (pl. a DCCD002 menüje és demói) skálázó nélkül is teljes képernyősek.
- A KDE-ablakszabály X11-en árthat: a kis indítóablakokat is teljes képernyőre
  nyújtja (a tartalmuk a sarokban marad).
- **Wine virtuális asztal** (a „Teljes képernyő” beállítás nélkül, `explorer /desktop`):
  X11-en sem jó (2026-11-20, DCCD002): a menü kétszer, egymásra csúszva jelent meg.
- **X11-en a felbontásváltás után** a kilépéskor a kijelző felbontása nem mindig áll
  vissza, és a Plasma-asztal felső része fekete marad. Helyreállítás: `xrandr --auto`
  (szükség esetén `plasmashell --replace`). Ötlet: a launcher X11-en a játék kilépése
  után maga állítsa vissza a felbontást.

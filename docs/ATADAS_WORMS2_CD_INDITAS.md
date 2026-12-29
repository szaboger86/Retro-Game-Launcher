# Átadás: a Worms 2 a telepítőt indítja a frontend.exe helyett (2026-12-29)

Állapot: javítva a 0.7.2-ben (`0ade723`, `f302952`, preview ág).

## Tünet
A preview csomagban (0.7.1~preview202612280747) telepítés után a Worms 2 indításakor
a CD-n lévő `AUTORUN/GAME/SETUP.EXE` futott le, nem a `frontend.exe`.

## Ok (a kód alapján megerősítve, élő adaton nem reprodukálható)
- Indításkor a `disc_executable` mindig felülírja az `executable_path`-t
  (`apps/ui/main_window_parts/game_actions.py`, `launch_game`).
- A játék "CD-ről futó" típusként került felvételre: a `_prefill_disc_executable`
  (`apps/ui/add_game_wizard.py`) a `find_installer` eredményét, a SETUP.EXE-t írta be.
- A `run_wine_installer_and_find_game` a telepítés után csak az `executable_path`-ot
  állította át, a `disc_executable` bent maradt (a "Nincs telepítve" újratelepítés és a
  "Játék .exe újrakeresése" is ezt a függvényt hívja).
- A tesztgépen a Worms2 bejegyzés és a prefix már nem volt meg, ezért a konkrét
  kialakulási lánc nem bizonyítható.

## Mit javítottunk
1. `run_wine_installer_and_find_game`: sikeres játék-exe választás után
   `game_data.pop("disc_executable", None)`. A hívók ugyanazt a dictet mentik.
2. Új hiba, külön javítva: a launcher bezáráskor nem csatolta le a játékokhoz felcsatolt
   ISO-kat (a Dolphinban látszottak). Most a `MainWindow.closeEvent` hívja a
   `release_game_discs`-t; ahol a prefixben még fut wineserver
   (`wine_settings.prefix_has_wineserver`), ott a lemez felcsatolva marad.

## Döntések
- A hivatalos autorun (`Setup.now.exe`, Flash/Shockwave menü, videólejátszás
  bepipálása) Wine alatt használhatatlan, ezért nem indítjuk telepítés után. A videó
  nélkül marad. Ha mégis kell: előbb kézi Wine-próbával kell megnézni, hogy a menü
  megjelenik-e a prefixben.

## Még nyitott
- A CD-s típus előtöltése (`_prefill_disc_executable`) továbbra is a telepítőt (SETUP.EXE)
  ajánlja fel indítófájlnak. Érdemes kihagyni belőle; a DCCD002-es profilt is érinti,
  ezért külön döntés.
- A játék kilépésekor a lemez nem csatolódik le, csak a launcher bezárásakor. Összeomlott
  launchernél a lemez bent maradhat.
- Két árva loop-eszköz (`/dev/loop4`, `/dev/loop5`) maradt felcsatolás nélkül; kézzel
  lecsatolhatók.
- A videóbejátszás Waylanden (bal felső sarok, inverz színek) a SETUP.EXE-s indításnál
  látszhatott (Plus/cnc-ddraw nélkül); a `frontend.exe`-s indításnál újra ellenőrizni.

## Szabályok
Push csak kérésre. Ágak: dev -> preview -> main. Verzió: docs/VERZIOZAS.md.
A válasz magyarul, közérthetően.

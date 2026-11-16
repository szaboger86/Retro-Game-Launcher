# Ötlet: ismeretlen Windows-os játék és lemezképek (GTA-sorozat)

Állapot: csak ötlet, még nincs elkezdve. (2026-11-16)
Kapcsolódik: `TAMOGATOTT_GEPEK_OTLET.md`, `ROADMAP_UI_RUNTIME.md` (6. és 19/6. pont).

## 1. Döntés: mit csinál a program ismeretlen játéknál?

Alapelv: ne ígérjen semmit, de adjon biztonságos alapot, és a sikerből tanuljon.

Három szint, a program mindig kimondja, melyiken van:

1. **Ismert játék + tesztelt gép:** a profil automatikusan megjön, egy kattintás.
   Felirat: "Tesztelt (dátum, Wine-verzió)".
2. **Ismert játék + ismeretlen gép:** a profil megjön, de jelzi: "Ezen a gépen még
   nem próbáltuk". (A Crysis-nál a rendszer Wine-ja nem működött, a 10.8-staging igen.)
3. **Ismeretlen játék:**
   - alap: a `default` profil (Win7, saját prefix játékonként, rendszer Wine);
   - nem telepít találgatásból komponenst, DXVK-t vagy runnert;
   - pár rövid kérdés: telepítő vagy kész mappa, 32/64 bit, régi/újabb játék;
     a válasz egy "régi" (winxp + d3dx9 + vcrun6) vagy "újabb" (win10 + DXVK) sablont választ;
   - az első indítás után "Működött?" gomb. Igen: rákérdez, mentse-e saját
     profilnak. Nem: megnyílik a log és a haladó eszközök (winecfg, winetricks,
     másik Wine-verzió, másik exe);
   - az ismeretlen játék is indítható, csak "Nem tesztelt" jelöléssel.

Nyitott kérdések:
- Hány kérdés legyen? (Javaslat: minimum, a fentiek.)
- A "Működött?" automatikusan mentsen profilt, vagy kérdezzen? (Javaslat: kérdezzen.)

## 2. Lemezképek (ISO) ismeretlen játékhoz

A launcher ma is tud ISO-t felcsatolni (`apps/core/iso_mount.py`: R: meghajtó,
CD-ROM típus, több lemez). Ami hiányzik: hogy a program a lemezből kitalálja,
mi az.

### 2.1 Lemezkép vizsgálata ("ujjlenyomat")

Hozzáadáskor a program root nélkül felcsatolja az ISO-t, és megnézi:

- a kötetcímkét (volume label);
- a gyökérmappa fájljait: `setup.exe`, `autorun.inf`, `gta2.exe`, `gta3.exe`,
  `gta-vc.exe`, `gta_sa.exe`, `install.exe`;
- a fő exe fejlécét: sima MZ (DOS) vagy PE (Windows), 32 vagy 64 bit.

Ebből javaslat jön:

- DOS-os exe -> `dosbox` runtime (nem Wine);
- Windows exe, régi fájlok -> "régi" Wine-sablon;
- ismert kötetcímke vagy fájlnév -> konkrét profil (a `suggest_profile` ma csak a
  játék nevéből tippel, ez kiegészítené a lemez tartalmával).

Ez azért is jó, mert a felhasználó nem tudja fejből, melyik lemez melyik játék
vagy melyik rendszerre való.

### 2.2 Tömeges felvétel: "Lemezek egy mappából"

Egy mappa összes ISO-ját felveszi jelölt listaként, állapottal: **Ismeretlen**,
**Működik**, **Részben**, **Nem megy**. A felhasználó végigpróbálja őket, az
állapotot egy gombbal átállítja. Így a most talált GTA-lemezek egy tesztlistává
válnak, és a "mi működik" kérdés nem fejben marad.

### 2.3 A GTA-sorozat (tesztelendő, nem tényként)

A sorrend a valószínű nehézség szerint (a végső állapotot a tesztlista mondja ki):

| Játék | Várható út | Megjegyzés |
|---|---|---|
| GTA (1) | DOSBox vagy Wine | Van DOS-os és Windows-os kiadás is; az ujjlenyomat dönt. |
| GTA2 | Wine, "régi" sablon (win98/winxp) | Úgy rémlik, működik; ez legyen az első teszt és a minta-profil. |
| GTA III | Wine, winxp | Lemezvédelem miatt ISO-ról gond lehet. |
| Vice City | Wine, winxp | Mint a GTA III. |
| San Andreas | Wine, winxp, d3dx9 | A roadmap profillistáján már szerepel. |

Ha egy lemez lemezvédelem miatt nem indul ISO-ról, a már meglévő
`crack_installer.py` mechanizmus (saját, jogtiszta példányhoz) a bevált út, ezt a
lemezvizsgálat csak jelezheti ("lemezvédelem gyanús").

### 2.4 Javasolt első lépések

1. GTA2 felvétele kézzel a mostani varázslóval, a log és a beállítások
   feljegyzése (ebből lesz az első "régi" profil).
2. A többi GTA-lemez felvétele jelöltként, az állapot kézi vezetésével
   (2.2 pont; elég egy egyszerű JSON-mező).
3. Utána a lemezvizsgálat (2.1) megírása, hogy a következő ismeretlen lemeznél
   a program már ajánljon.

## 3. Amit most nem csinálunk

- Nincs közös adatbázis, szerver vagy GitHub; a profilokat saját tesztek alapján
  bővítjük (lásd `TAMOGATOTT_GEPEK_OTLET.md`).
- Nincs "garantált" ígéret, csak "tesztelt" címke dátummal.

## 4. GTA2 konkrét eset (2026-11-16, ~/Games/GTA)

Amit a mappában találtunk:
- `GTA2/` egy CD másolata (Autorun.inf, `Install/Setup.exe`, InstallShield .cab-ok,
  `Movie/`, `GTAudio/`), 453 MB, nem ISO.
- `GTA2/crack/gta2.exe` már benne van, és kézzel be is másolva (a crack-másolást
  itt NEM automatizáljuk, a felhasználó kérésére).
- `gta.iso` (770 MB, kötetcímke: SAJA_T_FA_J) külön, még nem azonosított.
- A gépen nincs ISO-készítő (genisoimage / mkisofs / xorriso).

Igények:
1. Játékcél: Windows 95/98 (vagy kompatibilis mód) -> a "régi" Wine-sablon (win98).
2. A játéknak CD kell, de nem ISO-ban van -> a játék Tulajdonságok ablakába új
   **Lemez** fül (az ISO-k felcsatolása, lemezcsere, lásd `iso_mount.py`).
3. Telepítőből ISO gyártása.

Javaslat (egyszerűbb, mint az ISO gyártása):
- A **Lemez fül forrása lehet ISO vagy mappa**. Mappa esetén nem kell ISO: az R:
  meghajtó közvetlenül a mappára mutat és CD-ROM típusú (ugyanaz, mint az ISO
  felcsatolt mappájánál). A telepítő és a lemezellenőrzés is "CD-t" lát, a GTA2
  mappa változtatás nélkül használható.
- Az **"ISO készítése mappából"** gomb opcionális, külön lépés (például
  archiváláshoz). Ehhez `genisoimage` vagy `xorriso` kell; a program ezt a már
  meglévő "hiányzó csomag" mechanizmussal kérje (lásd roadmap 4. pont).
- A Lemez fül tartalma: forrás (ISO vagy mappa), több lemez listája, "Behelyezés"
  / lemezcsere, a meghajtóbetű (alapból R:), kötetcímke (egyes játékok ezt
  ellenőrzik).
- GTA2 sorrend: (a) a mappa mint CD felvétele, telepítő futtatása win98 módban;
  (b) a crack kézzel bemásolva (nem automatizáljuk); (c) a működő beállításból
  profil.

## 5. Lemez fül (2026-11-16)

Kész (dev ág, nincs commitolva, élesben nem próbálva):
- `apps/ui/game_discs_tab.py`: a Tulajdonságok ablak **Lemez** füle (csak Wine-os
  játéknál): ISO vagy mappa hozzáadása, eltávolítás, felcsatolás / leválasztás,
  állapot soronként (felcsatolva / mappa / hiányzik), **ISO készítése mappából**
  (külön szálon; sikeres készítés után felajánlja a mappa lecserélését az ISO-ra).
- `apps/core/iso_mount.py`: a lemez forrása lehet mappa is (nincs felcsatolás, az
  R: közvetlenül a mappára mutat); `make_iso_from_folder` (genisoimage / mkisofs /
  xorriso, Joliet + Rock Ridge).
- Az ISO készítéséhez telepíteni kell: `sudo apt install genisoimage`.
- A lemezlista a Mentés gombbal kerül a játékba (`iso_path` = 1. lemez, `iso_paths`
  több lemeznél).

Terv (még nincs megírva): a főbeállításokba **Lemezek** fül, ami az összes játék
összes felcsatolt lemezét listázza (játék, lemez, csatolási hely), egy gombbal
leválasztható mindegyik, és innen is indítható az "ISO készítése mappából".
Alapja: a `~/.local/share/retro-game-launcher/mounts/` mappa és `os.path.ismount`.

Nem része: a telepítő indítása mappa-lemezről (a varázsló ma csak .exe / .iso
telepítőt vár); a crack automatikus másolása.

## 6. Működő receptek (2026-11-16, LOQ, Wayland -> X11 nélkül is a launcherből)

### GTA2 (CD-s, SafeDisc-es)
- Prefix: **32 bites (`win32`)**, Windows verzió **`win95`**. 64 bites prefixben
  (`Program Files (x86)`) az exe összeomlott; az architektúra utólag nem váltható,
  ezért a felvételkor kell beállítani.
- Telepítő: az ISO (vagy a lemez másolata); a lemezt a launcher az **udisks**-szel
  csatolja (mint a Dolphin), így a Wine valódi CD-ROM-nak látja, kötetcímkével.
- Telepítés után az eredeti `gta2.exe` (286 KB, védett) helyére a **crack**
  (`crack/gta2.exe`, 2,2 MB) kerül, **kézzel** (nem automatizáljuk). Újratelepítés
  felülírja, ilyenkor újra be kell másolni.
- **Teljes képernyős** mód: ablakos módban "security failure" jött, teljesben nem.
- Ismert apróság: a GTA2 Manager ablak alja levágott (kozmetikai, a gombok működnek).
- Ha a Wine-os "Program váratlan hiba" (page fault a 0042D39D címen) jön: az eredeti,
  crack nélküli exe fut.

### Red Alert (2 CD, Win95-ös telepítő)
- Telepítő: `SETUP.EXE` (a CD1 gyökeréből, a `SETUP95` a másik jelölt), Windows verzió `win95`.
- Játék: `WESTWOOD/REDALERT/RA95.EXE`; teljes képernyőn is fut.
- Lemez: CD1 és CD2 a Lemez fülön; a Dolphinnal csatolt ISO-t a launcher használja.
- Az ISO-s telepítés az autorun.inf miatt az AUTORUN.EXE menüt indítaná: a lemezen
  kiválasztható telepítő ("Telepítő a lemezen" mező) még hiányzik a varázslóból.
- Az 1.08-as patch (`RA108USP.EXE`) a `WESTWOOD/REDALERT` mappába kerül (nagybetűs útvonal!).

### Tanulságok a lemezekről
- A fuseiso + sima mappa-link nem ad kötetcímkét; az udisks (loop-eszköz) igen. Ez
  most az elsődleges, a fuseiso csak tartalék.
- Az elhalt fuseiso-csatolás ("Transport endpoint is not connected") letiltotta az
  újracsatolást; a launcher ezt most felismeri és leválasztja.

## 7. Ötlet: "Játékprofil létrehozása" gomb (később)

Állapot: csak ötlet, még nincs elkezdve. (2026-11-16)

Folyamat: egy játékot kipróbálunk, és ha jól fut, a Tulajdonságok **Általános** fülén a
**Játékprofil létrehozása** gomb a játék beállításaiból profilt készít, ahogy a
Harry Potternél már megcsináltuk (`apps/core/wine_profiles.py`). Ez a roadmap 19/6.
pontja ("sikeres kézi beállítás mentése saját profilként").

### Mit mentene (a játék `wine_settings`-éből)
- Windows verzió, architektúra (`win32` / `win64`), winetricks-komponensek,
  regisztrybejegyzések, `env`, teljes képernyő, `executable`.
- A névből `match` kulcsszavak (pl. "gta2", "red alert"), hogy az ismeretlen játék
  később felismerhető legyen.
- A mentések és beállítások helye (`saves` kulcs), ha a Mentések fül már ismeri.

### Mit hagyunk ki (géphez kötött)
- a prefix és az ISO abszolút útvonala;
- a `wine_runner` abszolút útvonala;
- a `prime_offload`;
- az udisks-csatolás adatai.

### "Beépített" vagy "saját" profil
Ma a profilok a kódban vannak (`PROFILES`). A gombbal létrehozott profil inkább egy
külön JSON fájlba kerülne az adatmappában (**saját profil**), amit a program a
beépítettek mellé betölt: nem kell kódot átírni, a gomb azonnal használható. A
beépítetté előléptetés külön lépés: a JSON kimásolása a kódba vagy a csomagba kerülő
profilmappába.

### Érdemes beletenni
- **Megjegyzés mező**: a gépies beállítás nem fedi le a kézi lépéseket (GTA2: crack
  bemásolása; Red Alert: 1.08-as patch).
- **"Tesztelve" bejegyzés**: gép, Wine-verzió, dátum. Kapcsolódik a
  `TAMOGATOTT_GEPEK_OTLET.md` ötlethez.

### Nyitott kérdések
- Hol legyen a saját profilok mappája (adatmappa `profiles/`)?
- Ütközéskor (azonos `match`) a saját vagy a beépített profil nyerjen? (Javaslat: a saját.)

### Need for Speed Underground 2 (Smart Install Maker repack) - LOQ: nem megy, ThinkPad: megy
- A telepítő (`Setup.exe`, 400 MB, Smart Install Maker) a LOQ-n a launcherrel **és a Lutrisszal is**
  ugyanúgy viselkedik: a varázsló ablaka megjelenik, de részben fekete (levágott szöveg,
  fekete gombok), a folyamat közben ~65% CPU-n fut. A ThinkPaden Lutrisszal "next, next,
  finish" volt. Tehát nem a launcher a hibás, hanem a LOQ (hibrid AMD + NVIDIA, Debian 13).
- Kipróbálva LOQ-n, eredménytelenül: Wayland és X11, Windows XP mód, Wine 10.0 (rendszer),
  10.8-staging, dw-proton 11 (wine-cachyos), kompozíció felfüggesztése.
- Nem kipróbált ötletek: Windows 10 mód a telepítőhöz, virtuális asztal, AMD-re kényszerítés
  (az X szerver már az AMD-t használja, ezért valószínűleg nem segít).
- Terv: telepítés a ThinkPaden, a kész prefix átmásolása (mint a Crysisnél).
- A prefixet a Beállítások -> Wine oldalon lehet kezelni / törölni.

# GTA San Andreas Wine alatt – tapasztalatok (2026-11-18)

Lezárt kísérlet. A felhasználó a GTA San Andreas-szal nem foglalkozik tovább; aki Windows-on
akar vele játszani, annak ott gond nélkül fut. Ez a leírás azért készült, hogy ha a téma
mégis előkerül (vagy hasonló játék jön), ne kelljen elölről kezdeni.

---

## 1. Környezet

| | |
|---|---|
| Gép | Lenovo ThinkPad, AMD Radeon 680M, kijelző 1920×1200 (16:10) |
| Rendszer | Debian 13, KDE Plasma – **X11 és Wayland munkamenet is kipróbálva** |
| Wine | a rendszer Wine-ja (Debian), nem külön runner |
| Indítás | Retro-Game-Launcher (`Retro-Game-Launcher/dev-data`, fejlesztői adatok) |
| Forrás | `/home/szaboger/Games/Grand Theft Auto/GTA San Andreas/gta san andreas.iso` |
| Futtatható fájl | `drive_c/Program Files/Rockstar Games/GTA San Andreas/gta_sa.exe` |

A launcher játékbeállításai (`games.json`, profil: `default`):

```
windows_version: winxp      arch: win32
resolution: 1920x1080       fullscreen: true
gamescope: false            disable_sync: false      prime_offload: false
```

---

## 2. Eredmények röviden

| Munkamenet | Mód | Eredmény |
|---|---|---|
| X11 | sima `wine` | elindult, de a megjelenítés nem volt jó / nem stabil |
| X11 | virtuális asztal 1920×1080 (`explorer /desktop=…`) | ablakban fut, nem tölti ki a 1920×1200-as kijelzőt |
| X11 | gamescope `-w 1920 -h 1080` | elindult, nem lett jobb |
| **Wayland** | **sima `wine`, teljes képernyő, gamescope nélkül, 1920×1080** | ✅ **rendesen fut, többszöri indításra is** |

Egyik futásnál sem volt összeomlás: a játék mindig elindult, és a menüből szabályosan lépett
ki (a `gta_sa.set` mentése egy másodperccel a kilépés előtt történt). A gondok a megjelenítéssel
voltak, nem a játék működésével.

---

## 3. Miért ment Waylandon jobban, mint X11-en?

- **X11:** a Wine minden indításkor *ténylegesen átváltja* a kijelző felbontását
  (1920×1200 → 1920×1080), kilépéskor vissza. Laptop kijelzőn, KDE kompozitorral ez a valódi
  módváltás könnyen félresikerül (villogás, rossz méret marad, a következő indítás „örökli”).
- **Wayland:** a kijelző felbontása sosem változik; az XWayland csak elhiteti a játékkal, hogy
  1920×1080-ban fut, és a képet a kompozitor skálázza. Nincs mit elrontani.

Mellékhatás: a 16:9-es (1920×1080) kép a 16:10-es kijelzőn kicsit nyújtva jelenik meg. Ha a
játék kínál 1920×1200-at, azt érdemes választani (a launcherben és a játék
*Options → Display Setup → Resolution* menüjében is).

**Ellentét a többi játékkal:**
- Crysis: Waylandon a *játék saját felbontása = natív kijelzőfelbontás* kell, különben elcsúszik
  az egér (lásd `CRYSIS_WINE_TAPASZTALATOK.md`).
- Red Alert (640×400): Waylandon gamescope kell, `-w 640 -h 400`; a gamescope belső felbontásának
  pontosan meg kell egyeznie a játékéval, különben a kép a sarokba kerül.
- GTA SA: Waylandon semmi trükk nem kellett.

---

## 4. A naplókban látható hibák – mind ártalmatlanok

| Üzenet | Jelentés |
|---|---|
| `err:quartz:image_presenter_PresentImage Failed to blit` (akár több százszor) | az intróvideók (Rockstar-logók) DirectShow-lejátszása; a játék megy tovább |
| `err:quartz:send_buffer Failed to get a sample` / `BaseMemAllocator_Decommit` | ugyanez, a videó leállításakor |
| `err:xvidmode:ComputeGammaFromRamp low-biased gamma ramp … rejected` | a játék fényerő-/gammaállítása; X11-es xvidmode jelzés |
| `err:d3d:wined3d_swapchain_resize_buffers Something's still holding back buffer 0` | ablak-/felbontásváltáskor, nem okozott gondot |
| `NtUserChangeDisplaySettings … returned -2` + `Failed to set primary display settings` | virtuális asztal módban, a Wine nem tudott kijelzőmódot váltani |
| `Initialised SoundManager`, `Shutdown pool …` | a játék saját, normális naplósorai |
| gamescope: `Failed to bind socket … X0`, `xkbcomp … keycode 708`, `same buffer committed twice`, `terminate called…` / `Broken pipe` | a gamescope szokásos indulási/leállási zaja |
| telepítéskor: `err:ole:… 0x80004002`, `start_rpcss`, `setupapi … Unsupported style(s) 0x10` | új prefix létrehozásakor a Wine szokásos üzenetei |

---

## 5. A telepítés – InstallShield-buktatók

1. **A `setup.exe` azonnal kilép.** Átadja a munkát egy ideiglenes példányának
   (`C:\users\…\Temp\setXXXX.tmp -deleter …`) és kilép. A launcher ezt úgy érzékeli, hogy kész a
   telepítés: kiírja „A telepítő háttérfolyamatainak befejezése...”, **csak 20 mp-ig vár**
   (`wait_for_prefix_processes(…, timeout=20)` a `apps/ui/wine_install_dialog.py`-ban), aztán
   továbblép, miközben a tényleges telepítés még el sem kezdődött.
2. **Waylandon (XWayland) a telepítő háttérablaka fekete** (696×528), a kis
   „InstallShield Wizard” és a **kérdés-ablak mögötte/alatta** van:
   *„Would you like to create GTA San Andreas shortcut on Desktop?” – Igen / Nem*.
   **A telepítő erre vár, a fájlmásolás csak a válasz után indul.** Alt+Tab vagy a tálcán a
   telepítő ikonja hozza elő.
3. Az ISO-t a launcher udisks-szel csatolja fel (`/media/szaboger/<kötetnév>`, a prefixben `R:`
   meghajtó). Ez a 2026-11-18-i második telepítésnél is rendben volt.

---

## 6. Launcher-tanulságok (ha valaha folytatódik a fejlesztés)

- [ ] **Telepítés-figyelés:** ne a `setup.exe` kilépése jelentse a telepítés végét; a launcher
      addig várjon, amíg a prefixben fut Wine-folyamat (InstallShield, WiX Burn és hasonló
      „önmagát klónozó” telepítők miatt). A 20 mp-es időkorlát kevés.
- [ ] Telepítés közben figyelmeztessen, ha a telepítő ablaka nem látszik / kérdésre várhat.
- [ ] A GTA SA-hoz nem kell külön profil: `winxp`, `win32`, teljes képernyő, gamescope nélkül
      Waylandon működik. A felbontás alapértéke legyen a kijelző natív felbontása.

---

## 7. Állapot a lezáráskor (2026-11-18)

- A korábbi, működő telepítés prefixe (`dev-data/wineprefixes/grand-theft-auto--san-andreas`)
  már nincs meg.
- A második telepítési kísérlet prefixe megmaradt: `dev-data/wineprefixes/gta-san-andreas`
  (~644 MB, **a játékfájlok nincsenek benne**, a telepítő nem fejeződött be).
- Az ISO a lezáráskor még fel volt csatolva: `/media/szaboger/0645_21082020`.
- A `dev-data/games.json`-ban még szerepel a „GTA San Andreas” bejegyzés.

Takarítás, ha már nem kell: a launcherben a játék törlése (a prefix törlésére „Igen”), vagy
kézzel a fenti prefixmappa törlése és az ISO leválasztása (`udisksctl unmount -b /dev/loop4`).

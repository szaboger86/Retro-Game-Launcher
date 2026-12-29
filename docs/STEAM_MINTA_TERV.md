# Steam-minta: "egy kattintás, bármilyen gépen" – javaslat az RGL-hez

Állapot: az 1. fázis (rögzített runner) helyett a umu-launcher (UMU-Proton) épült be, 2026-12-15 – lásd `UMU_TAPASZTALATOK.md` és a 9. pont
Dátum: 2026-11-20

## 1. Cél

Egy játékot egyszer beállítunk, és utána ugyanúgy elindul:
- bármilyen gépen (AMD Ryzen + AMD iGPU, Intel, GeForce RTX stb.),
- hónapok és évek múlva is,
- a felhasználónak nem kell Wine-t, DXVK-t vagy registry-t piszkálnia.

A mostani probléma: a rendszer Wine-ja frissül, és közben a játékok beállításai elromlanak.

## 2. Hogyan oldja meg ezt a Steam (Proton)

1. **Rögzített Wine-változat.** A Valve saját Proton-t ad, a Steam maga tölti le, és nem a rendszer Wine-ját használja.
2. **Rögzített könyvtárak (Steam Linux Runtime).** A játék nem a disztró könyvtárait használja, hanem egy fix csomagot.
3. **Játékonkénti javítások előre elkészítve.** Indítási kapcsolók, extra DLL-ek, kerülőutak. A Steam automatikusan rárakja ezeket.
4. **DirectX → Vulkan fordítás (DXVK, VKD3D).** A videókártya-gyártók közti különbséget a Vulkan elfedi, ezért ugyanaz a beállítás AMD-n és NVIDIA-n is működik.
5. **Játékonként külön prefix.** Egy játék hibája nem érinti a többit.

## 3. Javasolt felépítés az RGL-ben

### 3.1 Saját, rögzített runner
- Az RGL a saját adatmappájába tölt le egy konkrét Wine/Proton-GE verziót (pl. `runners/proton-ge-X.Y/`), és mindig azt használja.
- Ellenőrző összeg (checksum) mentése, hogy a fájl ne változhasson észrevétlenül.
- A rendszer Wine-ja csak tartalék legyen, ha a saját runner hiányzik.
- Frissítés csak akkor, ha a felhasználó kéri. A régi verzió megmarad.
- **A használt Proton a `.deb` csomag része (Gergely javaslata, 2026-11-20).** A telepítő magával viszi a pontosan használt runner-verziót, és azzal települ, így új gépen nincs külön letöltés, és a verzió biztosan ugyanaz. A recept a verziót név szerint hivatkozza.
  - Mérethatár: a runner pár száz MB, ezért két csomag is szóba jön: `retro-game-launcher` (maga a program) és `retro-game-launcher-runner` (a Proton). A program ilyenkor függőségként húzza be a runnert, és a kettő külön frissíthető.
  - A régi runner-verziók megmaradhatnak egymás mellett, hogy a régi receptek ne törjenek el.
  - Licenc: a Wine és a Proton-GE szabad szoftver, a csomagba tehető, a licencfájlokat és a forrás hivatkozását mellé kell adni.
  - Tartalék: ha a csomagban nincs meg a kért verzió, a program letölti az ellenőrző összeggel (lásd fent).
- Kapcsolódó meglévő fájlok (a fájlnevek alapján): `wine_runners.py`, `runner_dialog.py`.

### 3.2 Játékonkénti "recept" (recipe) fájl
Egy kis szöveges fájl (pl. TOML vagy JSON) minden játékhoz, például:

```
név: Worms 2
típus: windows
runner: proton-ge-X.Y
dxvk: igen/nem/verzió
ddraw_wrapper: cnc-ddraw / dgVoodoo2 / nincs
dll_overrides: ...
env: ...
winetricks: [csak rögzített, szükséges csomagok]
indító exe: worms2.exe
megjegyzés: ...
```

- A recept a játék mappájában vagy az RGL receptmappájában lenne, és indításkor automatikusan alkalmazódna.
- A `docs` mappában lévő tapasztalatjegyzetekből (Crysis, GTA SA, Worms 2) ezek a receptek kinyerhetők.
- Kapcsolódó meglévő fájlok: `wine_profiles.py`, `game_config.py`, `supported_games.py`, `cnc_ddraw.py`.

### 3.3 Játékonkénti izolált prefix
- Minden játék saját prefixet kap, a recept alapján generálva, és szükség esetén újragenerálható.
- Kapcsolódó meglévő fájlok: `wine_prefixes.py`, `prefix_isolation.py`.

### 3.4 Teszt-státusz
- Minden recepthez státusz: `tesztelt` / `működik hibákkal` / `nem tesztelt`, plusz melyik gépen és runnerrel tesztelték.
- Ez helyettesíti a korábbi "hardverlista" ötletet. A Vulkan miatt a legtöbb játéknál nem a hardver a kérdés, hanem a runner és a recept.
- Szerver nincs: a receptek egy sima GitHub repóban (fájlok) is megosztható lennének, ha később kell.

### 3.5 A cél pontosítása: hardverfüggetlen profil, nem egy gép másolata (Gergely javaslata, 2026-11-20)

**Nem az a cél**, hogy a ThinkPadon beállítjuk a játékot, elmentjük a játéklistát minden beállítással, és a LOQ-n ez "majd működik".
**Az a cél**, hogy a profil a *játék igényeit* írja le, és ThinkPaden, LOQ-n és bármilyen más gépen is működjön.

Ehhez a beállításokat három rétegre kell bontani:

1. **Játék-réteg (a recept):** amit maga a játék kér, gépfüggetlenül. Például: 640×480-ban fut, cnc-ddraw kell, ez a DLL override kell, ez az indító exe. Ez kerül a megosztható recept fájlba.
2. **Gép-réteg (automatikusan észlelve indításkor):** ami a géptől függ, és amit nem szabad a receptbe beleírni. Például: X11 vagy Wayland, a képernyő felbontása, videókártya-gyártó és Vulkan támogatás, hangkártya/MIDI. Ezt az RGL magától kideríti, a felhasználónak nem kell megadnia.
3. **Felhasználói felülírás:** csak ha a felhasználó maga át akar állítani valamit. Gépenként külön, helyi `.ini`/`.conf` fájlban.

A recept ne tartalmazzon abszolút útvonalat, monitorfelbontást, GPU-nevet vagy gépnevet.

**Változatok (variants) a recepten belül.** Ugyanaz a játék X11-en és Waylanden másképp viselkedhet (lásd `JATEKOK_X11_WAYLAND.md`: pl. a Time Commando demó). A recept ezért több változatot tartalmazhat, és az RGL a gép-réteg alapján választ közülük:

```
változat "wayland": cnc-ddraw + KDE-ablakszabály
változat "x11":     Wine saját felbontásváltás, szabály nélkül
```

**Hogyan érhető el, hogy ne kelljen minden hardveren végigtesztelni?**
Nem lehet teljesen megspórolni a tesztelést, de sokat lehet automatizálni: a **tartalék-sorrend** (fallback ladder). Ha egy játék első indításakor a kép rossz (sarokba ül, fehér háttér stb.), az RGL a következő változatot próbálja (pl. cnc-ddraw → gamescope → virtuális asztal), és egy kérdéssel megkérdezi a felhasználót: "Jól néz ki?". Ha igen, azt a változatot **elmenti az adott gép helyi fájljába**, és legközelebb azonnal azzal indul. Így a gép saját magát tanítja be, egyszer, és nem kézzel, hanem a program segítségével.

A teszt-státusz (3.4) ezután csak tájékoztató napló ("ezen a gépen, ezzel a változattal működött"), nem előfeltétel.

## 4. Mi a nehéz és mi nem

| Rész | Nehézség |
|---|---|
| Saját runner letöltése és használata | könnyű–közepes |
| Recept fájlformátum + alkalmazás indításkor | közepes |
| Izolált prefix recept alapján | közepes (részben megvan) |
| Receptek összegyűjtése sok játékra | **ez a legtöbb munka**, nem a kódolás |
| Retro játékok (DirectDraw, régi D3D, DOS) | külön segédek kellenek (cnc-ddraw, dgVoodoo2, DOSBox) |

## 5. Korlátok (őszintén)

- A DXVK csak a Direct3D 9/10/11 játékoknál segít. A régi DirectDraw/Direct3D 1–7 játékokhoz wrapper kell, ezért a retro játékoknál több a kézi beállítás.
- "10 évig működik" nem garantálható, de a rögzített runner + recept + izolált prefix a legjobb esély rá.
- Videókártya-driver (Vulkan támogatás) továbbra is kell a gépen.

## 6. Lépések (egymás után, mindegyik külön működő állapot)

1. **Fázis 1 – runner:** saját rögzített Wine/Proton-GE letöltése és használata a rendszer Wine helyett.
2. **Fázis 2 – recept:** receptformátum kitalálása, 1–2 játékra (pl. Worms 2) kézzel megírva, indításkor alkalmazva.
3. **Fázis 3 – prefix:** prefix generálása a receptből, tiszta gépen újratesztelve.
4. **Fázis 4 – státusz és tesztelés:** teszt-státusz mező, második gépen (ThinkPad / más) ellenőrzés.
5. **Fázis 5 (később):** receptek megosztása (repó), új játékok hozzáadása a wizardban receptként.

## 7. Megvalósíthatóság Codex-szel / Code-dal

Igen, kivitelezhető, mert nem egy nagy átírás, hanem egymásra épülő kis lépések, és mindegyik külön tesztelhető. Javasolt menet a megszokott módon: Codex/Code megírja és teszteli, te lefuttatod és szólsz a hibákról, utána jön a következő fázis. Az első feladatnak a Fázis 1 való (rögzített runner), mert az adja a legnagyobb stabilitást.

## 8. Nyitott kérdések

- Proton-GE vagy sima Wine (pl. Wine-staging) legyen a rögzített runner?
- Egy `.deb` csomag legyen a runnerrel együtt, vagy két külön csomag (program + runner)?
- A recept formátuma TOML vagy JSON legyen?
- A receptek hol legyenek: a játék mappájában vagy központi mappában?
- A régi játékoknál (DirectDraw) melyik wrapper legyen az alapértelmezett?

## 9. Megvalósítás: umu-launcher (2026-12-15)

A „saját, rögzített runner” (3.1) és a „játékonkénti javítások” (2. pont, 3.) helyett az RGL a
**umu-launchert** használja, ami a Steam Protonját, a Steam Linux Runtime-ot és a protonfixes
javításait hozza Steam nélkül:

- Az új Windows-os játékok alapból umu-val (UMU-Proton) indulnak, ha a umu telepítve van és működik.
- A játék azonosítóját (GAMEID) a launcher a Proton `umu-database.csv`-jéből keresi ki, a
  protonfixes ez alapján alkalmazza a játék javításait.
- A profil csak kivétel: a játékra szabott beállítások (Windows-verzió, registry, winetricks,
  cnc-ddraw stb.) umu alatt is érvényesek, a `"umu": False` pedig visszaváltja a játékot Wine-ra.
- A régi, Wine-nal létrehozott prefixek Wine-nal futnak tovább. Ha a umu nincs meg, az új
  játékoknál is a Wine a tartalék.

A Proton-verziót a umu frissíti (mint a Steam). Ha egy játéknak egy adott verzió kell, a
`umu_proton` kulccsal rögzíthető. Részletek, mérések, teendők: `UMU_TAPASZTALATOK.md`.

**Módosítás (2026-12-16): a umu opcionális lett.** Az új játékok Wine-nal futnak, a umu-t a
`"umu": True` (vagy a Futtató = „umu (Proton)”) kéri. Ok: a gyűjtemény főleg régi,
DirectDraw-os / 32 bites játék, ezeknél a Proton nem segít, a Crysis pedig vele nem indult
(`UMU_TAPASZTALATOK.md`, 2. és 4.1).

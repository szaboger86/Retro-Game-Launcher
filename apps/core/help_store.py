"""
Retro Game Launcher - a szerkeszthető súgó témái

Egy téma egy Markdown fájl az adatmappa `help/` könyvtárában (a telepített és a
fejlesztői példány saját témákat kap). Első induláskor néhány kezdő témát
létrehozunk, utána a felhasználó szabadon szerkesztheti, bővítheti vagy törölheti
őket. A téma címe a fájl első "# " sora.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from apps.core.game_store import APP_DATA_DIR
from apps.core.logger import get_logger


logger = get_logger(__name__)

HELP_DIR = APP_DATA_DIR / "help"


@dataclass(frozen=True)
class HelpTopic:
    slug: str   # a fájl neve kiterjesztés nélkül
    title: str


DEFAULT_TOPICS: dict[str, str] = {
    "hang-midi-foglalt-kimenet": """# MIDI-zene és a foglalt hangkimenet

Régi játékok (pl. DCCD002) MIDI-zenéjét a FluidSynth szintetizátor szólaltatja meg.

## Miért néma utána az mpv?

Ha a FluidSynth a játék után is fut, a hangkimenetet (pl. a HDMI-n lévő Soundbart)
foglalva tartja – akkor is, ha épp nem szól. Az mpv filmnézéskor (AC3/EAC3 átvitelhez)
közvetlenül nyitná meg ugyanazt az eszközt, de az foglalt, ezért hang nélkül marad.

## A megoldás

- **Beállítások > Hang > MIDI csak játék közben** (alapból be): a launcher a játék
  indításakor elindítja a MIDI-t, a kilépéskor pedig leállítja – ha nem fut más,
  a launcherből indított játék.
- **A MIDI-szolgáltatás ne induljon el bejelentkezéskor:** különben az első játékig
  foglalhatja a hangkimenetet.
- **Eszközök > Hangkimenet felszabadítása…:** kiírja, mi használja most a
  hangkimeneteket, és a kijelölteket bezárja (pl. egy futva maradt FluidSynth-et, vagy
  játék előtt egy nyitva felejtett mpv-t). A hangrendszer alapfolyamatai nem zárhatók be.
""",
    "a-program-hasznalata": """# A program használata

Ez a súgó a Retro Game Launcher és a játékok tudnivalóit gyűjti. A bal oldali listából
válassz témát; a **Szerkesztés** gombbal átírhatod, az **Új téma** gombbal újat vehetsz fel.
A szöveg Markdown formátumú (pl. `# Cím`, `**félkövér**`, `- lista`).

- Játék felvétele: *Új játék* gomb a főablakban.
- Egy játék beállításai: jobb gomb a játékon, majd *Tulajdonságok*.
- A játékok telepítési és indítási naplói a játék *Tulajdonságok* ablakában, a *Naplók*
  fülön vannak (játékonként kikapcsolhatók). A launcher saját naplója: *Súgó > Napló megnyitása*.
""",
    "dosbox-teljes-kepernyo-es-kilepes": """# DOSBox: teljes képernyő és kilépés

| Művelet | Billentyű / parancs |
|---|---|
| Teljes képernyő be/ki | `Alt` + `Enter` |
| DOSBox azonnali bezárása | `Ctrl` + `F9` |
| Egér elengedése / befogása | `Ctrl` + `F10` |
| Lassítás / gyorsítás (cycles) | `Ctrl` + `F11` / `Ctrl` + `F12` |
| Kilépés a DOS promptból | `exit` parancs |

A teljes képernyő alapértelmezett bekapcsolásához a DOSBox konfigurációjában:
`fullscreen=true`.
""",
    "wine-jatekok": """# Wine-játékok: gyakori tudnivalók

- Minden játék saját Wine-prefixet kap az adatmappa `wineprefixes/` könyvtárában.
- Ha a játék egy másodperc után kilép, nézd meg a legutóbbi indítás naplóját
  (*Tulajdonságok > Naplók*) és a játék saját naplóját (pl. `Game.log` a játék mappájában).
- Waylandon az egér elcsúszhat, ha a játék nem a kijelző natív felbontásában fut.
- Az Esync/Fsync kikapcsolása (Tulajdonságok, Wine fül) egyes játékoknál kritikus.
- A játék mappáját a *Tulajdonságok* ablak **Mappa tallózása** gombja nyitja meg.
""",
    "boritok-hozzaadasa": """# Borítóképek hozzáadása

A játékok képe (borító / ikon) a rácsnézetben, a listában és a parancsikonokon jelenik meg.
Ha egy játéknak nincs képe, színes monogram látszik helyette.

## Melyik kép jelenik meg?

1. A játék saját képe (*Tulajdonságok > Ikon > Ikontallózó...*), ha a fájl megvan.
2. A programmal szállított borító: a Wine-profilban megadott kép, vagy a program
   `cover/<Játék neve>/` mappájának képe (vagy az `icons/<Játék neve>.png`).

A név összevetésekor a kis- és nagybetű, a szóköz és az írásjelek nem számítanak
(a *Duke Nukem 3D* játékhoz jó a `cover/Duke Nukem 3D/` és a `cover/dukenukem3d/` is).
Ha a mappában több kép van, az élvez elsőbbséget, amelynek a nevében benne van a
`cover` szó. A demó a teljes verzió képét kapja.

Támogatott formátumok: PNG, JPG, SVG, ICO, BMP, WEBP.

## Saját kép egy játékhoz

*Tulajdonságok > Ikon > Ikontallózó...*, majd **Tallózás más helyről...**, és válaszd ki
a képet. A fejlesztői példányban (a forráskódból futtatva) a launcher a képet magától
bemásolja a program `cover/<Játék neve>/` mappájába, így a következő csomagba is bekerül.

## Borító, ami a programmal együtt települ

Így egy üres játéklistával telepített programban is megvan az ismert játékok képe:

1. Tedd a képet a forráskód `cover/<Játék neve>/` mappájába (vagy használd a fenti
   tallózást a fejlesztői példányban).
2. Ha a játéknak van Wine-profilja, a profil `cover` kulcsával a kép a játék nevétől
   függetlenül is hozzárendelhető (`apps/core/wine_profiles.py`).
3. Commit, majd új csomag építése (`packaging/deb/build_deb.sh`): a `cover/` és az
   `icons/` mappa bekerül a .deb-be.
""",
    "csalasok": """# Csalások (cheats)

Ide gyűjtheted a játékonkénti csalókódokat és tippeket, például így:

## Játék neve
- `kód` - mit csinál
""",
}


# Mely kezdő témák kerültek már a súgóba (a felhasználó által törölt téma ne jöjjön vissza,
# de a programmal később érkező új témák a meglévő súgóba is bekerüljenek).
SEEDED_FILE = HELP_DIR / ".kezdo-temak"

# A jelölőfájl előtti változatok ezeket a témákat hozták létre.
_SEEDED_BEFORE_MARKER = ("a-program-hasznalata", "dosbox-teljes-kepernyo-es-kilepes", "wine-jatekok", "csalasok")


def _read_seeded() -> set[str] | None:
    try:
        return {line.strip() for line in SEEDED_FILE.read_text(encoding="utf-8").splitlines() if line.strip()}
    except OSError:
        return None


def ensure_help_dir() -> None:
    """
    Első induláskor létrehozza a kezdő témákat; később csak a programmal újonnan
    érkező témákat adja hozzá (a felhasználó átírásaihoz és törléseihez nem nyúl).
    """

    try:
        if HELP_DIR.exists():
            seeded = _read_seeded()

            if seeded is None:
                seeded = set(_SEEDED_BEFORE_MARKER)
        else:
            seeded = set()

        HELP_DIR.mkdir(parents=True, exist_ok=True)
        added = False

        for slug, text in DEFAULT_TOPICS.items():
            if slug in seeded:
                continue

            path = HELP_DIR / f"{slug}.md"

            if not path.exists():
                path.write_text(text, encoding="utf-8")

            seeded.add(slug)
            added = True

        if added or not SEEDED_FILE.exists():
            SEEDED_FILE.write_text("\n".join(sorted(seeded)) + "\n", encoding="utf-8")
    except OSError as error:
        logger.warning("A súgó kezdő témái nem hozhatók létre: %s", error)


def _slugify(title: str) -> str:
    cleaned = "".join(char if char.isalnum() else "-" for char in title.strip().lower())
    cleaned = "-".join(part for part in cleaned.split("-") if part)

    return cleaned or "tema"


def title_of(text: str, fallback: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()

        if stripped.startswith("# "):
            return stripped[2:].strip() or fallback

    return fallback


def _path_for(slug: str) -> Path:
    # A slug nem tartalmazhat útvonalrészt: csak a súgó mappájába írunk.
    if not slug or Path(slug).name != slug:
        raise ValueError(f"Érvénytelen témaazonosító: {slug!r}")

    return HELP_DIR / f"{slug}.md"


def list_topics() -> list[HelpTopic]:
    ensure_help_dir()

    topics = []

    try:
        files = sorted(HELP_DIR.glob("*.md"))
    except OSError:
        return []

    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        topics.append(HelpTopic(path.stem, title_of(text, path.stem)))

    return sorted(topics, key=lambda topic: topic.title.casefold())


def read_topic(slug: str) -> str:
    return _path_for(slug).read_text(encoding="utf-8", errors="replace")


def save_topic(slug: str, text: str) -> HelpTopic:
    path = _path_for(slug)
    HELP_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")

    return HelpTopic(slug, title_of(text, slug))


def create_topic(title: str) -> HelpTopic:
    """Új, üres téma a megadott címmel; a fájlnév a címből készül, ütközéskor számozva."""

    title = title.strip()
    base = _slugify(title)
    slug, number = base, 2

    while _path_for(slug).exists():
        slug = f"{base}-{number}"
        number += 1

    return save_topic(slug, f"# {title}\n\n")


def delete_topic(slug: str) -> None:
    _path_for(slug).unlink(missing_ok=True)

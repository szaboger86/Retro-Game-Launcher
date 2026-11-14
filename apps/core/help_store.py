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
    "csalasok": """# Csalások (cheats)

Ide gyűjtheted a játékonkénti csalókódokat és tippeket, például így:

## Játék neve
- `kód` - mit csinál
""",
}


def _seed_defaults() -> None:
    HELP_DIR.mkdir(parents=True, exist_ok=True)

    for slug, text in DEFAULT_TOPICS.items():
        (HELP_DIR / f"{slug}.md").write_text(text, encoding="utf-8")


def ensure_help_dir() -> None:
    """Első induláskor létrehozza a kezdő témákat (a könyvtár meglétekor nem nyúl semmihez)."""

    if HELP_DIR.exists():
        return

    try:
        _seed_defaults()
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

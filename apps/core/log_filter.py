"""
Retro Game Launcher - a játék kimenetének szűrője (önálló szkript)

A játék (Wine, gamescope, DOSBox) kimenete ezen keresztül kerül a játék naplójába:
- levágja a terminál színkódjait (pl. "\\x1b[0;33m"),
- az egymás után ismétlődő sorokat összevonja ("[az előző sor 312× ismétlődött]"),
  mert pl. a gamescope másodpercenként sokszor írja ugyanazt a figyelmeztetést.

Külön folyamatként fut (python3 log_filter.py <naplófájl>), a szabványos bemenetéről
olvas, így akkor is tovább naplóz, ha a launcher közben bezárul. Szándékosan nem
importál semmit az apps csomagból.
"""

from __future__ import annotations

import re
import sys

ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def repeat_note(count: int) -> str:
    return f"[az előző sor {count}× ismétlődött]\n"


def filter_stream(source, target) -> None:
    previous: str | None = None
    repeats = 0

    for raw in source:
        line = ANSI_ESCAPE.sub("", raw.decode("utf-8", errors="replace")).rstrip("\r\n") + "\n"

        if line == previous:
            repeats += 1
            continue

        if repeats:
            target.write(repeat_note(repeats))
            repeats = 0

        target.write(line)
        target.flush()
        previous = line

    if repeats:
        target.write(repeat_note(repeats))
        target.flush()


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Használat: log_filter.py <naplófájl>", file=sys.stderr)
        return 2

    with open(argv[1], "a", encoding="utf-8") as target:
        filter_stream(sys.stdin.buffer, target)

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

# app/core/logger.py
# ----------------------
#
# A launcher saját naplója (Súgó > Napló megnyitása). Az adatmappa logs/ alá kerül, és
# nem törlődik indításkor: csak kézzel, vagy a Beállításokban választott időközönként
# (hetente / havonta). A játékok naplói külön vannak (apps/core/game_logs.py).

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path

from apps.core.game_store import APP_DATA_DIR


LOG_DIR = APP_DATA_DIR / "logs"
LOG_FILE = LOG_DIR / "launcher.log"

CLEANUP_MANUAL = "manual"
CLEANUP_WEEKLY = "weekly"
CLEANUP_MONTHLY = "monthly"
CLEANUP_MODES = (CLEANUP_MANUAL, CLEANUP_WEEKLY, CLEANUP_MONTHLY)
CLEANUP_LABELS = {
    CLEANUP_MANUAL: "Csak kézzel",
    CLEANUP_WEEKLY: "Hetente",
    CLEANUP_MONTHLY: "Havonta",
}
_CLEANUP_PERIODS = {CLEANUP_WEEKLY: timedelta(days=7), CLEANUP_MONTHLY: timedelta(days=30)}


def clear_launcher_log() -> None:
    """Kiüríti a launcher naplóját (a futó naplózás ugyanabba a fájlba ír tovább)."""

    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        LOG_FILE.write_text("", encoding="utf-8")
    except OSError as error:
        logging.getLogger(__name__).warning("A napló törlése nem sikerült: %s", error)
        return

    _remember_cleanup(datetime.now())


def _remember_cleanup(moment: datetime) -> None:
    # Itt importáljuk: az app_settings is ezt a modult használja a naplózáshoz.
    from apps.core.app_settings import load_settings, save_settings

    settings = load_settings()
    settings["log_cleared_at"] = moment.isoformat(timespec="seconds")
    save_settings(settings)


def _cleanup_if_due() -> None:
    """Indításkor kiüríti a naplót, ha a beállított időköz (hét / hónap) letelt."""

    from apps.core.app_settings import load_settings

    settings = load_settings()
    period = _CLEANUP_PERIODS.get(settings.get("log_cleanup"))
    now = datetime.now()

    try:
        cleared_at = datetime.fromisoformat(str(settings.get("log_cleared_at")))
    except ValueError:
        cleared_at = None

    if cleared_at is None:
        # Az első indításkor csak megjegyezzük, honnan számoljuk az időközt.
        _remember_cleanup(now)
        return

    if period is not None and now - cleared_at >= period:
        try:
            LOG_FILE.write_text("", encoding="utf-8")
        except OSError:
            return

        _remember_cleanup(now)


def setup_logging() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    _cleanup_if_due()

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)

    # Ne duplázódjanak a log sorok, ha valamiért újra meghívódik.
    if root_logger.handlers:
        root_logger.handlers.clear()

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG)
    console_handler.setFormatter(formatter)

    # Hozzáfűz (mode="a"): a korábbi indítások sorai megmaradnak.
    file_handler = logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)

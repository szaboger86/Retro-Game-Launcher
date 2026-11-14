from __future__ import annotations

import subprocess
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtGui import QFont, QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from apps.core.iso_mount import (
    IsoMountError,
    find_installer,
    link_cdrom_drive,
    mount_iso,
    mount_point_for,
)
from apps.core.game_logs import KIND_INSTALL, new_log_path
from apps.core.logger import get_logger
from apps.core.wine_game_finder import snapshot_exe_files
from apps.core.wine_settings import (
    WineSetupError,
    _slugify,
    apply_wine_settings,
    mark_drive_as_cdrom,
    start_wine_installer,
    wait_for_prefix_processes,
    wine_env_for_game,
    wine_prefix_path,
)



logger = get_logger(__name__)


class _WineWorker(QThread):
    """Minden lassú Wine-művelet itt fut, hogy a felület ne fagyjon le."""

    status = Signal(str)
    log = Signal(str)
    prepare_failed = Signal(str)
    # A prefix nem jött létre: a telepítő / játék sem indulhat (nem csak részleges hiba).
    setup_fatal = Signal(str)

    def __init__(self, game: dict, installer_path: str | None, parent=None) -> None:
        super().__init__(parent)

        self._game = game
        self._installer_path = installer_path
        self._cancelled = False
        self._process: subprocess.Popen | None = None

        self.files_before: set[Path] = set()
        self.cancelled_result = False

    def _mount_iso_and_find_installer(self, iso_path: str) -> str | None:
        mount_dir = mount_iso(iso_path, mount_point_for(_slugify(self._game.get("name", "game"))))
        prefix = wine_prefix_path(self._game)

        link_cdrom_drive(prefix, mount_dir)
        mark_drive_as_cdrom(self._game)

        installer = find_installer(mount_dir)
        return str(installer) if installer else None

    def cancel(self) -> None:
        self._cancelled = True

        if self._process is not None and self._process.poll() is None:
            self._kill_prefix()

    def _kill_prefix(self) -> None:
        try:
            subprocess.run(
                ["wineserver", "-k"],
                env=wine_env_for_game(self._game),
                check=False,
                capture_output=True,
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            logger.warning("A Wine-folyamatok leállítása nem sikerült: %s", error)

    def run(self) -> None:
        self.status.emit("A Wine-prefix előkészítése... (ez eltarthat egy ideig)")

        try:
            apply_wine_settings(
                self._game,
                progress=self.status.emit,
                should_cancel=lambda: self._cancelled,
                output=self.log.emit,
            )
        except WineSetupError as error:
            logger.warning("A Wine-prefix nem jött létre: %s", error)
            self.log.emit(f"[HIBA] {error}")
            self.setup_fatal.emit(str(error))
            return
        except Exception as error:
            logger.warning("A Wine-beállítások előkészítése nem sikerült: %s", error)
            self.prepare_failed.emit(str(error))

        if self._installer_path is None or self._cancelled:
            self.cancelled_result = self._cancelled
            return

        if self._installer_path.lower().endswith(".iso"):
            self.status.emit("Az ISO felcsatolása...")

            try:
                self._installer_path = self._mount_iso_and_find_installer(self._installer_path)
            except IsoMountError as error:
                self.prepare_failed.emit(str(error))
                return

            if self._installer_path is None:
                self.prepare_failed.emit(
                    "Az ISO felcsatolva (R: meghajtó), de nem találtam rajta telepítőt. "
                    "Indítsd kézzel a Tulajdonságok ablakból."
                )
                return

        self.files_before = snapshot_exe_files(wine_prefix_path(self._game))

        try:
            self._process = start_wine_installer(self._game, self._installer_path)
        except OSError as error:
            logger.warning("A telepítő indítása nem sikerült: %s", error)
            self.prepare_failed.emit(str(error))
            return

        self.status.emit(
            "A telepítő fut a Wine-ablakban. Fejezd be a telepítést, "
            "ez az ablak utána magától bezárul."
        )

        while self._process.poll() is None:
            if self._cancelled:
                self.cancelled_result = True
                return

            time.sleep(0.3)

        self.status.emit("A telepítő háttérfolyamatainak befejezése...")
        wait_for_prefix_processes(self._game, timeout=20)


class WineInstallDialog(QDialog):
    """
    Előkészíti a Wine-prefixet, és ha van telepítő, le is futtatja.
    Nem blokkolja a felületet, és bármikor megszakítható.
    """

    def __init__(
        self,
        game: dict,
        installer_path: str | None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.setWindowTitle("Telepítés folyamatban" if installer_path else "Wine előkészítése")
        self.setMinimumWidth(640)

        self.error: str | None = None
        # Igaz, ha a Wine-prefix nem jött létre (a hiba nem csak részleges).
        self.fatal = False
        self._elapsed = 0
        # A játék saját, időbélyeges telepítési naplója (None, ha a naplózás ki van kapcsolva).
        self._log_file: Path | None = new_log_path(game, KIND_INSTALL)

        self._label = QLabel("Indítás...")
        self._label.setWordWrap(True)

        bar = QProgressBar()
        bar.setRange(0, 0)

        self._elapsed_label = QLabel("Eltelt idő: 0 mp")

        # "Terminál": a Wine / winetricks kimenete élőben, hogy látszódjon, halad-e.
        self._log_view = QPlainTextEdit()
        self._log_view.setReadOnly(True)
        self._log_view.setMaximumBlockCount(3000)
        self._log_view.setMinimumHeight(220)
        monospace = QFont("monospace")
        monospace.setStyleHint(QFont.StyleHint.Monospace)
        self._log_view.setFont(monospace)

        self._details_button = QPushButton("Részletek elrejtése")
        self._details_button.clicked.connect(self._toggle_details)

        self._cancel_button = QPushButton("Megszakítás")
        self._cancel_button.clicked.connect(self._cancel)

        buttons = QHBoxLayout()
        buttons.addWidget(self._details_button)
        buttons.addStretch(1)
        buttons.addWidget(self._cancel_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self._label)
        layout.addWidget(bar)
        layout.addWidget(self._elapsed_label)
        layout.addWidget(self._log_view, 1)
        layout.addLayout(buttons)

        if self._log_file is not None:
            title = "Telepítés" if installer_path else "Wine előkészítése"
            self._write_log_line(
                f"# {game.get('name', '')} - {title}, "
                f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                + (f"\n# Telepítő: {installer_path}" if installer_path else "")
            )

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)

        self._worker = _WineWorker(game, installer_path, self)
        self._worker.status.connect(self._label.setText)
        self._worker.status.connect(
            lambda text: self._append_log(f"# [{datetime.now().strftime('%H:%M:%S')}] {text}")
        )
        self._worker.log.connect(self._append_log)
        self._worker.prepare_failed.connect(self._on_error)
        self._worker.setup_fatal.connect(self._on_fatal)
        self._worker.finished.connect(self._on_finished)

    def exec(self) -> int:
        self._worker.start()
        return super().exec()

    @property
    def files_before(self) -> set[Path]:
        return self._worker.files_before

    @property
    def was_cancelled(self) -> bool:
        return self._worker.cancelled_result

    def _tick(self) -> None:
        self._elapsed += 1
        minutes, seconds = divmod(self._elapsed, 60)
        self._elapsed_label.setText(
            f"Eltelt idő: {minutes} perc {seconds} mp" if minutes else f"Eltelt idő: {seconds} mp"
        )

    def _append_log(self, line: str) -> None:
        self._log_view.appendPlainText(line)
        self._log_view.moveCursor(QTextCursor.MoveOperation.End)
        self._write_log_line(line)

    def _write_log_line(self, line: str) -> None:
        if self._log_file is None:
            return

        try:
            with self._log_file.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        except OSError:
            pass

    def _toggle_details(self) -> None:
        visible = not self._log_view.isVisible()
        self._log_view.setVisible(visible)
        self._details_button.setText("Részletek elrejtése" if visible else "Részletek megjelenítése")

    def _on_error(self, message: str) -> None:
        self.error = message

    def _on_fatal(self, message: str) -> None:
        self.error = message
        self.fatal = True

    def _on_finished(self) -> None:
        self._timer.stop()
        self.accept()

    def _cancel(self) -> None:
        self._cancel_button.setEnabled(False)
        self._label.setText("Megszakítás...")
        self._worker.cancel()

    def reject(self) -> None:
        # Esc / ablak bezárása is megszakításként működik.
        self._cancel()

    def closeEvent(self, event) -> None:
        self._cancel()
        event.ignore()

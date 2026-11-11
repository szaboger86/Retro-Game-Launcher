from __future__ import annotations

import subprocess
import time
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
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
from apps.core.logger import get_logger
from apps.core.wine_game_finder import snapshot_exe_files
from apps.core.wine_settings import (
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
    prepare_failed = Signal(str)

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
            )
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
        self.setMinimumWidth(480)

        self.error: str | None = None

        self._label = QLabel("Indítás...")
        self._label.setWordWrap(True)

        bar = QProgressBar()
        bar.setRange(0, 0)

        self._cancel_button = QPushButton("Megszakítás")
        self._cancel_button.clicked.connect(self._cancel)

        layout = QVBoxLayout(self)
        layout.addWidget(self._label)
        layout.addWidget(bar)
        layout.addWidget(self._cancel_button)

        self._worker = _WineWorker(game, installer_path, self)
        self._worker.status.connect(self._label.setText)
        self._worker.prepare_failed.connect(self._on_error)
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

    def _on_error(self, message: str) -> None:
        self.error = message

    def _on_finished(self) -> None:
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

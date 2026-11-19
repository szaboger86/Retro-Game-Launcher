from __future__ import annotations

import subprocess
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtGui import QFont, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QGroupBox,
    QMessageBox,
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
    disc_label,
    disc_mount_point,
    find_installer,
    game_discs,
    insert_disc,
    link_cdrom_drive,
    mount_iso,
)
from apps.core.game_logs import KIND_INSTALL, new_log_path
from apps.core.logger import get_logger
from apps.core.wine_game_finder import snapshot_exe_files
from apps.core.wine_settings import (
    WineSetupError,
    game_slug,
    apply_wine_settings,
    mark_drive_as_cdrom,
    prefix_user_processes,
    start_wine_installer,
    wine_env_for_game,
    wine_prefix_path,
)



logger = get_logger(__name__)


class _WineWorker(QThread):
    """Minden lassú Wine-művelet itt fut, hogy a felület ne fagyjon le."""

    status = Signal(str)
    log = Signal(str)
    prepare_failed = Signal(str)
    installer_started = Signal()
    # A prefix nem jött létre: a telepítő / játék sem indulhat (nem csak részleges hiba).
    setup_fatal = Signal(str)

    def __init__(self, game: dict, installer_path: str | None, parent=None) -> None:
        super().__init__(parent)

        self._game = game
        self._installer_path = installer_path
        self._cancelled = False
        # A felhasználó jelezte ("Kész a telepítés"), hogy nem kell tovább várni.
        self._user_done = False
        self._process: subprocess.Popen | None = None

        self.files_before: set[Path] = set()
        self.cancelled_result = False

    def _mount_iso_and_find_installer(self, iso_path: str) -> str | None:
        mount_dir = mount_iso(iso_path, disc_mount_point(game_slug(self._game), 0))
        prefix = wine_prefix_path(self._game)

        link_cdrom_drive(prefix, mount_dir)
        mark_drive_as_cdrom(self._game)

        preferred = (self._game.get("wine_settings") or {}).get("installer")
        installer = find_installer(mount_dir, preferred)
        return str(installer) if installer else None

    def finish_waiting(self) -> None:
        """A felhasználó szerint a telepítés kész: a még futó ablakok nyitva maradnak."""

        self._user_done = True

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

        self.installer_started.emit()
        self.status.emit(
            "A telepítő fut a Wine-ablakban. Fejezd be a telepítést, "
            "ez az ablak utána magától bezárul."
        )

        while self._process.poll() is None:
            if self._cancelled:
                self.cancelled_result = True
                return

            if self._user_done:
                return

            time.sleep(0.3)

        self._wait_for_remaining_installers()

    # Ennyi ideig várunk, ha már csak a Wine saját háttérfolyamatai futnak, de a
    # wineserver mégsem áll le (a régi, rövid időkorlátos viselkedés).
    IDLE_GRACE_SECONDS = 15

    def _wait_for_remaining_installers(self) -> None:
        """
        A telepítő kilépése után megvárja, hogy a prefixben ne fusson más program.

        Sok régi telepítő (autorun-menü, InstallShield-indító) csak elindítja a
        valódi telepítőt, és kilép: ilyenkor a telepítés még el sem kezdődött.
        Időkorlát nincs, a felhasználó a "Kész a telepítés" gombbal léphet tovább.
        """

        self.status.emit("A telepítő kilépett. Várakozás a további telepítőablakokra...")

        try:
            waiter = subprocess.Popen(
                ["wineserver", "-w"],
                env=wine_env_for_game(self._game),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as error:
            logger.warning("A wineserver várakozás nem indult el: %s", error)
            return

        shown: list[str] | None = None
        idle_since: float | None = None
        next_check = 0.0

        try:
            while waiter.poll() is None:
                if self._cancelled:
                    self.cancelled_result = True
                    return

                if self._user_done:
                    self.log.emit("# A felhasználó jelezte, hogy a telepítés kész.")
                    return

                now = time.monotonic()

                if now >= next_check:
                    next_check = now + 2
                    running = prefix_user_processes(self._game)

                    if running != shown:
                        shown = running

                        if running:
                            self.log.emit("# Még fut a prefixben: " + ", ".join(running))
                            self.status.emit(
                                "A telepítés még tart, fut: " + ", ".join(running) + ". "
                                "Fejezd be a telepítést (a végén megnyíló ablakokat zárd be), "
                                "vagy kattints a „Kész a telepítés” gombra."
                            )
                        else:
                            self.status.emit("A telepítő háttérfolyamatainak befejezése...")

                    if running:
                        idle_since = None
                    elif idle_since is None:
                        idle_since = now
                    elif now - idle_since >= self.IDLE_GRACE_SECONDS:
                        logger.debug("Csak a Wine háttérfolyamatai futnak, nem várunk tovább.")
                        return

                time.sleep(0.3)
        finally:
            if waiter.poll() is None:
                waiter.kill()
                waiter.wait()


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

        # Ha a telepítő nem lép ki magától (vagy a végén megnyitott ablak nyitva marad).
        self._done_button = QPushButton("Kész a telepítés")
        self._done_button.setToolTip(
            "Akkor kattints rá, ha a telepítő már befejezte a munkáját, de ez az ablak "
            "még vár. A még nyitva lévő Wine-ablakok nem záródnak be."
        )
        self._done_button.setVisible(bool(installer_path))
        self._done_button.setEnabled(False)
        self._done_button.clicked.connect(self._finish_waiting)

        self._game = game
        self._discs = game_discs(game) if installer_path else []
        self._disc_box = self._build_disc_box() if len(self._discs) > 1 else None

        buttons = QHBoxLayout()
        buttons.addWidget(self._details_button)
        buttons.addStretch(1)
        buttons.addWidget(self._done_button)
        buttons.addWidget(self._cancel_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self._label)
        layout.addWidget(bar)
        layout.addWidget(self._elapsed_label)

        if self._disc_box is not None:
            layout.addWidget(self._disc_box)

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
        self._worker.installer_started.connect(self._enable_disc_swap)
        self._worker.installer_started.connect(lambda: self._done_button.setEnabled(True))

    # --- lemezcsere (több lemezes telepítő) -------------------------------

    def _build_disc_box(self) -> QGroupBox:
        box = QGroupBox("Lemezcsere")

        self._disc_status = QLabel()
        self._disc_status.setWordWrap(True)

        self._disc_combo = QComboBox()

        for index, iso_path in enumerate(self._discs):
            self._disc_combo.addItem(disc_label(iso_path, index), index)

        self._disc_button = QPushButton("Lemez behelyezése")
        self._disc_button.clicked.connect(self._swap_disc)

        hint = QLabel(
            "Ha a telepítő a következő lemezt kéri, válaszd ki itt, kattints a "
            "„Lemez behelyezése” gombra, majd a telepítő ablakában az OK / Tovább gombra."
        )
        hint.setWordWrap(True)

        row = QHBoxLayout()
        row.addWidget(self._disc_combo, 1)
        row.addWidget(self._disc_button)

        layout = QVBoxLayout(box)
        layout.addWidget(self._disc_status)
        layout.addLayout(row)
        layout.addWidget(hint)

        self._current_disc = 0
        self._update_disc_status()
        self._disc_combo.setEnabled(False)
        self._disc_button.setEnabled(False)
        return box

    def _enable_disc_swap(self) -> None:
        if self._disc_box is None:
            return

        self._disc_combo.setEnabled(True)
        self._disc_button.setEnabled(True)
        # Kényelmi előválasztás: a következő lemez.
        self._disc_combo.setCurrentIndex(min(1, self._disc_combo.count() - 1))

    def _update_disc_status(self) -> None:
        self._disc_status.setText(
            "A meghajtóban (R:): " + disc_label(self._discs[self._current_disc], self._current_disc)
        )

    def _swap_disc(self) -> None:
        index = int(self._disc_combo.currentData())

        if index == self._current_disc:
            return

        iso_path = self._discs[index]
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

        try:
            insert_disc(iso_path, game_slug(self._game), index, wine_prefix_path(self._game))
        except (IsoMountError, OSError, subprocess.SubprocessError) as error:
            QApplication.restoreOverrideCursor()
            logger.warning("A lemezcsere nem sikerült: %s", error)
            self._append_log(f"# A lemezcsere nem sikerült: {error}")
            QMessageBox.warning(self, "Lemezcsere", f"A lemez behelyezése nem sikerült:\n\n{error}")
            return

        QApplication.restoreOverrideCursor()
        self._current_disc = index
        self._update_disc_status()
        self._append_log(f"# Lemezcsere: {disc_label(iso_path, index)}")

        if index + 1 < self._disc_combo.count():
            self._disc_combo.setCurrentIndex(index + 1)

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

        # A telepítés után az 1. lemez legyen a meghajtóban: a lemezellenőrzések
        # többnyire azt keresik.
        if self._disc_box is not None and self._current_disc != 0:
            try:
                insert_disc(self._discs[0], game_slug(self._game), 0, wine_prefix_path(self._game))
            except (IsoMountError, OSError, subprocess.SubprocessError) as error:
                logger.warning("Az 1. lemez visszahelyezése nem sikerült: %s", error)

        self.accept()

    def _finish_waiting(self) -> None:
        answer = QMessageBox.question(
            self,
            "Kész a telepítés?",
            "Csak akkor lépj tovább, ha a telepítő már befejezte a munkáját "
            "(vagy a végén elakadt).\n\nA még nyitva lévő Wine-ablakok nem záródnak be. "
            "Továbblépsz?",
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        self._done_button.setEnabled(False)
        self._label.setText("Továbblépés...")
        self._worker.finish_waiting()

    def _cancel(self) -> None:
        self._done_button.setEnabled(False)
        self._cancel_button.setEnabled(False)
        self._label.setText("Megszakítás...")
        self._worker.cancel()

    def reject(self) -> None:
        # Esc / ablak bezárása is megszakításként működik.
        self._cancel()

    def closeEvent(self, event) -> None:
        self._cancel()
        event.ignore()

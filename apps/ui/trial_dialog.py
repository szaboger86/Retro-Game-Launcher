"""
Retro Game Launcher - "Játék kipróbálása" ablak

Ismeretlen játék telepítése és indítása külön prefixben, kézzel választható
próbákkal. A játék csak akkor kerül a gyűjteménybe, ha a felhasználó működőnek
jelöli. Az ablak bezárása után a teszt megmarad ("Később").
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from apps.core import game_trial, iso_mount
from apps.core.game_logs import list_logs
from apps.core.game_store import load_games, save_games
from apps.core.logger import get_logger
from apps.core.wine_game_finder import find_game_candidates
from apps.core.wine_settings import game_slug, prefix_has_wineserver, wine_prefix_path
from apps.ui.game_exe_picker import choose_game_exe
from apps.ui.main_window_parts.game_actions import (
    _discard_cancelled_add,
    launch_game,
    release_game_discs,
)
from apps.ui.runner_dialog import ensure_wine_runner_gui
from apps.ui.wine_install_dialog import WineInstallDialog

logger = get_logger(__name__)

# Ennyi ideig várunk a játék megjelenésére, mielőtt "nem indult el"-nek vesszük.
START_GRACE_SECONDS = 30
# Ha a játék ennél hamarabb leáll, sikertelen indításnak számít.
MIN_RUN_SECONDS = 15

_SOURCE_FILTER = "Játékforrás (*.iso *.img *.exe);;Minden fájl (*)"


def _with_wait_cursor(function, *args):
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

    try:
        return function(*args)
    finally:
        QApplication.restoreOverrideCursor()


class NewTrialDialog(QDialog):
    """A vizsgálat eredménye, a név és az indítás módja."""

    def __init__(self, inspection: game_trial.Inspection, parent: QWidget | None = None):
        super().__init__(parent)

        self.setWindowTitle("Új teszt")
        self.setMinimumWidth(560)
        self._inspection = inspection

        found = []

        if inspection.label:
            found.append(f"Kötetcímke: {inspection.label}")

        if inspection.installer:
            found.append(f"Telepítő: {inspection.installer}")

        if inspection.bits:
            found.append(f"{inspection.bits} bites program")

        summary = QLabel("\n".join(found) or "Telepítőt nem találtam.")
        summary.setWordWrap(True)

        self.name_edit = QLineEdit(inspection.name)

        self.mode_combo = QComboBox()

        if inspection.installer:
            self.mode_combo.addItem("Telepítő futtatása", "install")

        if inspection.kind == "exe":
            self.mode_combo.addItem("A program közvetlen indítása (nem telepítő)", "direct")

            if not inspection.installer:
                self.mode_combo.addItem("Telepítő futtatása", "install")
        else:
            self.mode_combo.addItem("Telepítés nélkül, egy rajta lévő .exe indítása", "direct")

        self.arch_check = QCheckBox("32 bites prefix (nagyon régi játékhoz; utólag nem váltható)")

        form = QFormLayout()
        form.addRow("Név:", self.name_edit)
        form.addRow("Indítás módja:", self.mode_combo)
        form.addRow("", self.arch_check)

        buttons = QDialogButtonBox()
        buttons.addButton("Teszt indítása", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Mégse", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self._check)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(summary)

        for warning in inspection.warnings:
            label = QLabel("⚠ " + warning)
            label.setWordWrap(True)
            layout.addWidget(label)

        layout.addLayout(form)
        layout.addWidget(buttons)

    def _check(self) -> None:
        problem = game_trial.name_conflict(self.name_edit.text())

        if problem:
            QMessageBox.warning(self, "Új teszt", problem)
            return

        self.accept()


class TrialDialog(QDialog):
    """A folyamatban lévő tesztek listája és a kijelölt teszt próbái."""

    def __init__(self, window):
        super().__init__(window)

        self._window = window
        self._trial: dict | None = None
        self._loading = False
        self._seen_running = False
        self._waited = 0

        self.setWindowTitle("Játék kipróbálása")
        self.setMinimumSize(880, 560)

        self.list_widget = QListWidget()
        self.list_widget.currentRowChanged.connect(self._show_trial)

        new_file = QPushButton("Új teszt ISO-ból vagy .exe-ből...")
        new_file.clicked.connect(self._new_from_file)
        new_folder = QPushButton("Új teszt mappából...")
        new_folder.clicked.connect(self._new_from_folder)

        left = QVBoxLayout()
        left.addWidget(QLabel("Kipróbálás alatt:"))
        left.addWidget(self.list_widget, 1)
        left.addWidget(new_file)
        left.addWidget(new_folder)

        # Amíg a játék fut, ezek nem használhatók (a figyelő a kijelölt tesztre vár).
        self._locked_while_running = [self.list_widget, new_file, new_folder]

        self._panel = self._build_panel()

        columns = QHBoxLayout()
        columns.addLayout(left, 1)
        columns.addWidget(self._panel, 2)

        # A sikertelen telepítés / indítás jelzése (felugró ablak helyett).
        self._status = QStatusBar()
        self._status.setSizeGripEnabled(False)

        layout = QVBoxLayout(self)
        layout.addLayout(columns, 1)
        layout.addWidget(self._status)

        self._watch = QTimer(self)
        self._watch.setInterval(2000)
        self._watch.timeout.connect(self._check_game)

        self._reload()

    # --- felépítés ---------------------------------------------------------

    def _build_panel(self) -> QWidget:
        panel = QWidget()

        self._info = QLabel()
        self._info.setWordWrap(True)

        self._version = QComboBox()

        for value, label in game_trial.WINDOWS_VERSIONS:
            self._version.addItem(label, value)

        self._runner = QComboBox()
        self._runner.addItem("A rendszer Wine-ja", "")

        for name in game_trial.available_runners():
            self._runner.addItem(name, name)

        self._fullscreen = QCheckBox("Teljes képernyő (virtuális asztal nélkül)")

        self._frame = QCheckBox("Ablakkeret kényszerítése (KDE, virtuális asztalnál)")

        self._components: dict[str, QCheckBox] = {}
        tries = QGroupBox("Próbák (egyszerre egyet érdemes változtatni)")
        form = QFormLayout(tries)
        form.addRow("Windows-verzió:", self._version)
        form.addRow("Wine:", self._runner)
        form.addRow("", self._fullscreen)
        form.addRow("", self._frame)

        for verb, label, hint in game_trial.COMPONENTS:
            box = QCheckBox(label)
            box.setToolTip(hint)
            box.toggled.connect(self._store_options)
            self._components[verb] = box
            form.addRow("", box)

        note = QLabel("A már feltelepített komponens a prefixben marad, nem vehető ki.")
        note.setWordWrap(True)
        form.addRow(note)

        self._version.currentIndexChanged.connect(self._store_options)
        self._runner.currentIndexChanged.connect(self._store_options)
        self._fullscreen.toggled.connect(self._store_options)
        self._frame.toggled.connect(self._store_options)

        self._history = QListWidget()

        self._start_button = QPushButton("Indítás")
        self._start_button.setDefault(True)
        self._start_button.clicked.connect(self._start)

        install = QPushButton("Telepítő futtatása")
        install.clicked.connect(self._reinstall)
        self._install_button = install

        pick = QPushButton("Másik indítófájl...")
        pick.clicked.connect(self._pick_executable)
        self._pick_button = pick

        log = QPushButton("Napló")
        log.clicked.connect(self._show_log)

        worked = QPushButton("Működik, felveszem")
        worked.clicked.connect(self._accept_game)

        discard = QPushButton("Feladom (törlés)")
        discard.clicked.connect(self._discard)

        actions = QHBoxLayout()

        for button in (self._start_button, install, pick, log):
            actions.addWidget(button)

        verdict = QHBoxLayout()
        verdict.addWidget(worked)
        verdict.addStretch(1)
        verdict.addWidget(discard)

        layout = QVBoxLayout(panel)
        layout.addWidget(self._info)
        layout.addWidget(tries)
        layout.addLayout(actions)
        layout.addWidget(QLabel("Eddigi próbálkozások:"))
        layout.addWidget(self._history, 1)
        layout.addLayout(verdict)

        return panel

    def _notify(self, text: str) -> None:
        logger.info("Teszt: %s", text)
        self._status.showMessage(text)
        self._status.setToolTip(text)
        self._window.statusBar().showMessage(text, 15000)

    # --- lista és adatlap --------------------------------------------------

    def _reload(self, select: str = "") -> None:
        self._trials = game_trial.load_trials()
        self.list_widget.blockSignals(True)
        self.list_widget.clear()

        for trial in self._trials:
            self.list_widget.addItem(QListWidgetItem(trial["name"]))

        self.list_widget.blockSignals(False)

        row = next(
            (i for i, trial in enumerate(self._trials) if game_slug(trial) == select),
            0 if self._trials else -1,
        )
        self.list_widget.setCurrentRow(row)
        self._show_trial(row)

    def _show_trial(self, row: int) -> None:
        self._trial = self._trials[row] if 0 <= row < len(self._trials) else None
        self._panel.setEnabled(self._trial is not None)

        if self._trial is None:
            self._info.setText("Még nincs teszt. Kezdj egy újat a bal oldali gombokkal.")
            self._history.clear()
            return

        trial = self._trial
        settings = trial["wine_settings"]
        applied = trial[game_trial.TRIAL_KEY].get("applied") or {}
        installed = set(applied.get("winetricks") or [])

        self._loading = True
        self._version.setCurrentIndex(max(0, self._version.findData(settings.get("windows_version"))))
        runner = str(settings.get("wine_runner") or "")

        if runner and self._runner.findData(runner) < 0:
            self._runner.addItem(runner, runner)

        self._runner.setCurrentIndex(self._runner.findData(runner))
        self._fullscreen.setChecked(bool(settings.get("fullscreen")))
        self._frame.setChecked(bool(settings.get("kwin_frame")))

        verbs = set(settings.get("winetricks") or [])

        for verb, box in self._components.items():
            box.setChecked(verb in verbs)
            box.setEnabled(verb not in installed)

        self._loading = False

        executable = trial.get("executable_path") or "még nincs (futtasd a telepítőt, vagy válassz)"
        self._info.setText(f"<b>{trial['name']}</b><br>Indítófájl: {executable}")
        self._start_button.setEnabled(bool(trial.get("executable_path")))
        self._install_button.setEnabled(bool(trial.get("installer_path")))

        self._history.clear()

        for attempt in reversed(trial[game_trial.TRIAL_KEY]["attempts"]):
            mark = "✔ működött" if attempt.get("worked") else "✘ nem működött"
            self._history.addItem(f"{mark}: {attempt.get('settings', '')}")

    def _store_options(self, *_args) -> None:
        if self._loading or self._trial is None:
            return

        settings = self._trial["wine_settings"]
        settings["windows_version"] = self._version.currentData()
        settings["fullscreen"] = self._fullscreen.isChecked()

        if self._frame.isChecked() and not settings.get("kwin_frame"):
            settings.pop("kwin_frame_declined", None)

        settings["kwin_frame"] = self._frame.isChecked()

        if self._runner.currentData():
            settings["wine_runner"] = self._runner.currentData()
        else:
            settings.pop("wine_runner", None)

        # A profil saját, itt nem listázott komponensei megmaradnak.
        verbs = [v for v in settings.get("winetricks") or [] if v not in self._components]
        verbs += [verb for verb, box in self._components.items() if box.isChecked()]
        settings["winetricks"] = verbs

        game_trial.save_trial(self._trial)

    # --- új teszt ----------------------------------------------------------

    def _new_from_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Mit próbáljunk ki?", str(Path.home()), _SOURCE_FILTER
        )

        if path:
            self._new_trial(path)

    def _new_from_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "A játék mappája", str(Path.home()))

        if path:
            self._new_trial(path)

    def _new_trial(self, source: str) -> None:
        inspection = _with_wait_cursor(game_trial.inspect, source)
        dialog = NewTrialDialog(inspection, self)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        trial = game_trial.new_trial(
            dialog.name_edit.text(), "win32" if dialog.arch_check.isChecked() else ""
        )
        install = dialog.mode_combo.currentData() == "install"

        if inspection.kind == "iso":
            trial["iso_path"] = str(inspection.source)

            if install:
                trial["installer_path"] = str(inspection.source)
        elif inspection.kind == "folder":
            if install:
                trial["installer_path"] = str(inspection.source / inspection.installer)
        elif install:
            trial["installer_path"] = str(inspection.source)
        else:
            trial["executable_path"] = str(inspection.source)

        if not ensure_wine_runner_gui(self, trial):
            return

        # Semmi nem indul magától: előbb beállíthatók a próbák. A prefix az első
        # telepítéskor / indításkor jön létre.
        game_trial.save_trial(trial)

        if not install:
            if inspection.kind == "iso":
                self._pick_from_disc(trial)
            elif inspection.kind == "folder":
                self._pick_from_folder(trial, inspection.source)

        self._reload(game_slug(trial))
        button = "Telepítő futtatása" if install else "Indítás"
        self._notify(f"A teszt elkészült. Állítsd be a próbákat, majd: {button}.")

    def _pick_from_disc(self, trial: dict) -> None:
        mount_point = iso_mount.mount_point_for(game_slug(trial))

        try:
            root = _with_wait_cursor(iso_mount.mount_iso, trial["iso_path"], mount_point)
        except (iso_mount.IsoMountError, OSError) as error:
            QMessageBox.warning(self, "Lemez", str(error))
            return

        path, _ = QFileDialog.getOpenFileName(
            self, "A lemezen lévő indítófájl", str(root), "Windows programok (*.exe)"
        )

        if path and Path(path).is_relative_to(root):
            trial["executable_path"] = path
            trial["disc_executable"] = Path(path).relative_to(root).as_posix()
            game_trial.save_trial(trial)

    def _pick_from_folder(self, trial: dict, folder: Path) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "A játék indítófájlja", str(folder), "Windows programok (*.exe)"
        )

        if path:
            trial["executable_path"] = path
            game_trial.save_trial(trial)

    # --- prefix és telepítés -----------------------------------------------

    def _prepare_prefix(self, trial: dict) -> bool:
        """Létrehozza a prefixet / alkalmazza a megváltozott próbákat."""

        dialog = WineInstallDialog(trial, None, self)
        dialog.exec()

        if dialog.was_cancelled:
            return False

        if dialog.fatal:
            self._notify(f"A prefix nem jött létre: {dialog.error}")
            return False

        if dialog.error:
            self._notify(f"Nem minden beállítás sikerült: {dialog.error}")
        else:
            trial[game_trial.TRIAL_KEY]["applied"] = game_trial.applied_state(trial)
            game_trial.save_trial(trial)

        return True

    def _run_installer(self, trial: dict) -> None:
        """Megszakításkor a teszt megmarad: más próbákkal újra lehet telepíteni."""

        prefix = wine_prefix_path(trial)

        dialog = WineInstallDialog(trial, trial["installer_path"], self)
        dialog.exec()

        if dialog.was_cancelled:
            self._notify("A telepítés megszakítva. Módosíthatsz a próbákon, és újra futtathatod.")
            return

        if dialog.fatal:
            self._notify(f"A telepítő nem indult el: {dialog.error}")
            return

        if not dialog.error:
            trial[game_trial.TRIAL_KEY]["applied"] = game_trial.applied_state(trial)

        candidates = find_game_candidates(
            prefix, dialog.files_before, trial["installer_path"], trial.get("wine_settings")
        )
        chosen = choose_game_exe(self, prefix, candidates) if candidates else None

        if chosen:
            trial["executable_path"] = chosen
            trial.pop("disc_executable", None)

        game_trial.save_trial(trial)

        if dialog.error:
            self._notify(f"A telepítés közben hiba történt: {dialog.error}")
        elif chosen:
            self._notify("A telepítés kész, a játék indítható.")
        else:
            self._notify(
                "A telepítés nem hozott indítófájlt. Módosíts a próbákon és futtasd újra, "
                "vagy válaszd ki kézzel (Másik indítófájl)."
            )

    def _reinstall(self) -> None:
        trial = self._trial

        if trial is not None:
            self._run_installer(trial)
            self._reload(game_slug(trial))

    def _pick_executable(self) -> None:
        trial = self._trial

        if trial is None:
            return

        prefix = wine_prefix_path(trial)
        start = Path(trial.get("executable_path") or prefix / "drive_c").expanduser()
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Játék indítófájlja",
            str(start if start.is_dir() else start.parent),
            "Windows programok (*.exe);;Minden fájl (*)",
        )

        if path:
            trial["executable_path"] = path
            trial.pop("disc_executable", None)
            game_trial.save_trial(trial)
            self._reload(game_slug(trial))

    # --- indítás és értékelés ----------------------------------------------

    def _start(self) -> None:
        trial = self._trial

        if trial is None:
            return

        if not ensure_wine_runner_gui(self, trial):
            return

        if trial[game_trial.TRIAL_KEY].get("applied") != game_trial.applied_state(trial):
            if not self._prepare_prefix(trial):
                return

            self._reload(game_slug(trial))
            trial = self._trial

        # Hiányzó indítófájlnál a launch_game a gyűjtemény "telepítsem?" útjára menne.
        if not trial.get("disc_executable") and not Path(trial["executable_path"]).exists():
            QMessageBox.warning(self, "Indítás", "Az indítófájl nem található, válassz másikat.")
            return

        self._status.clearMessage()
        launch_game(self._window, trial, use_desktop_entry=False)
        game_trial.save_trial(trial)  # pl. az ablakszabályra adott "nem" megjegyzése

        self._seen_running = False
        self._waited = 0
        self._set_busy(True)
        self._watch.start()

    def _set_busy(self, busy: bool) -> None:
        for widget in (*self._locked_while_running, self._pick_button):
            widget.setEnabled(not busy)

        self._start_button.setEnabled(not busy)
        self._install_button.setEnabled(not busy and bool((self._trial or {}).get("installer_path")))

    def _check_game(self) -> None:
        """A játék kilépése után (vagy ha el sem indult) megkérdezi, működött-e."""

        running = prefix_has_wineserver(self._trial)
        self._waited += self._watch.interval() // 1000

        if running:
            self._seen_running = True
            return

        if not self._seen_running and self._waited < START_GRACE_SECONDS:
            return

        self._watch.stop()
        self._set_busy(False)

        if not self._seen_running or self._waited < MIN_RUN_SECONDS:
            self._record_failure("A játék nem indult el, vagy azonnal leállt.")
            return

        self._ask_result()

    def _record_failure(self, reason: str) -> None:
        game_trial.add_attempt(self._trial, False)
        game_trial.save_trial(self._trial)
        self._reload(game_slug(self._trial))
        self._notify(f"{reason} Módosíts a próbákon, és indítsd újra (részletek: Napló).")

    def _ask_result(self) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Működött?")
        box.setText(f"Működött a(z) {self._trial['name']}?")
        yes = box.addButton("Igen, felveszem", QMessageBox.ButtonRole.YesRole)
        no = box.addButton("Nem", QMessageBox.ButtonRole.NoRole)
        box.addButton("Később", QMessageBox.ButtonRole.RejectRole)
        box.exec()

        if box.clickedButton() is yes:
            self._accept_game()
        elif box.clickedButton() is no:
            self._record_failure("Nem működött.")

    def _show_log(self) -> None:
        if self._trial is None:
            return

        logs = list_logs(self._trial)

        if not logs:
            QMessageBox.information(self, "Napló", "Még nincs napló.")
            return

        # A list_logs a legfrissebbel kezd.
        try:
            text = logs[0].path.read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            text = str(error)

        dialog = QDialog(self)
        dialog.setWindowTitle(f"Napló: {logs[0].path.name}")
        dialog.resize(900, 600)
        view = QPlainTextEdit(text[-200_000:])
        view.setReadOnly(True)
        QVBoxLayout(dialog).addWidget(view)
        dialog.exec()

    def _accept_game(self) -> None:
        trial = self._trial

        if trial is None:
            return

        if not trial.get("executable_path"):
            QMessageBox.warning(self, "Felvétel", "Előbb válaszd ki a játék indítófájlját.")
            return

        if game_trial.is_in_collection(trial):
            QMessageBox.warning(self, "Felvétel", "Ilyen nevű játék már van a gyűjteményben.")
            return

        self._watch.stop()
        self._set_busy(False)
        game_trial.add_attempt(trial, True)

        games = load_games()
        games.append(game_trial.as_game(trial))
        save_games(games)
        game_trial.remove_trial(trial)

        self._window._reload_games()
        QMessageBox.information(self, "Felvéve", f"{trial['name']} bekerült a gyűjteménybe.")
        self._reload()

    def _discard(self) -> None:
        trial = self._trial

        if trial is None:
            return

        shared = game_trial.is_in_collection(trial)
        detail = (
            "A prefixet a gyűjtemény egyik játéka is használja, ezért az megmarad."
            if shared else
            "Törlődik a teszt Wine-prefixe (a beletelepített játékkal és mentésekkel) "
            "és a naplói. Ez nem vonható vissza. Az ISO / forrásfájlok megmaradnak."
        )
        answer = QMessageBox.question(
            self,
            "Teszt törlése",
            f"Törlöd a(z) {trial['name']} tesztet?\n\n{detail}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        self._watch.stop()
        self._set_busy(False)

        if not shared:
            _with_wait_cursor(_discard_cancelled_add, trial, False)

        game_trial.remove_trial(trial)
        self._reload()

    def done(self, result: int) -> None:
        self._watch.stop()
        # A tesztekhez felcsatolt lemezek ne maradjanak bent (futó játéknál maradnak).
        release_game_discs(game_trial.load_trials())
        super().done(result)


def open_trial_dialog(window) -> None:
    TrialDialog(window).exec()

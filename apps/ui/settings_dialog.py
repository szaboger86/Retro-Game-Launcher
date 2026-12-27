from pathlib import Path

from PySide6.QtCore import QLocale, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from apps.core import midi_service
from apps.ui.midi_repair import SILENT_TEXT, repair_with_dialog
from apps.core.game_store import APP_DATA_DIR
from apps.core.logger import CLEANUP_LABELS, CLEANUP_MODES, LOG_AREAS, apply_log_settings, get_logger
from apps.core.wine_settings import WINE_PREFIXES_DIR
from apps.core.app_settings import VIEW_GRID, VIEW_LIST, load_settings, save_settings
from apps.ui.theme import THEME_DARK, THEME_LIGHT
from apps.ui.ui_icons import ui_icon
from apps.ui.main_window_parts.game_grid import GROUP_MODES
from apps.core.system_packages import install_packages_in_terminal
from apps.ui.wine_prefix_page import WinePrefixPage


logger = get_logger(__name__)

_SOUNDFONT_NAMES = {
    "gm.dls": "Microsoft GS Wavetable (gm.dls)",
    "opl-3_fm_128m.sf2": "Sound Blaster FM / OPL3 (OPL-3_FM_128M)",
}


class SettingsDialog(QDialog):
    """
    A launcher saját beállításai, kategóriákra bontva:
    Általános, Megjelenés, Wine. Egyelőre a Megjelenés oldal él,
    a többi a későbbi bővítések helye.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setWindowTitle("Beállítások")
        self.setMinimumSize(520, 320)
        self.resize(820, 480)

        self._settings = load_settings()

        self.category_list = QListWidget()
        self.category_list.setFixedWidth(150)
        self.category_list.setIconSize(QSize(20, 20))

        self.pages = QStackedWidget()

        self._add_category("Általános", "settings", self._build_general_page())
        self._add_category("Megjelenés", "palette", self._build_appearance_page())
        self._add_category("Hang", "sound", self._build_sound_page())
        self.wine_page = WinePrefixPage()
        self._add_category("Wine", "wine", self.wine_page)
        self._add_category("Naplózás", "log", self._build_logging_page())

        self.category_list.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.category_list.setCurrentRow(1)

        # A MIDI-szolgáltatás állapota és a terminálos telepítés figyelése.
        self._install_process = None
        self._status_timer = QTimer(self)
        self._status_timer.timeout.connect(self._refresh_midi_status)
        self._status_timer.start(1500)
        self._refresh_midi_status()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        self._button_box = buttons

        # Állapotsor a gombok mellett (pl. ha az OK után a MIDI-szolgáltatás újraindul).
        self.status_line = QLabel()
        self.status_line.setStyleSheet("color: palette(placeholder-text);")
        footer = QHBoxLayout()
        footer.addWidget(self.status_line, 1)
        footer.addWidget(buttons)

        body = QHBoxLayout()
        body.addWidget(self.category_list)
        body.addWidget(self.pages, 1)

        layout = QVBoxLayout(self)
        layout.addLayout(body)
        layout.addLayout(footer)

    def done(self, result: int) -> None:
        # A Wine-oldal méretszámoló szála és a MIDI-állapot figyelése ne fusson tovább
        # a bezárt ablak mögött.
        self.wine_page.shutdown()
        self._status_timer.stop()
        super().done(result)

    def _add_category(self, title: str, icon_name: str, page: QWidget) -> None:
        self.category_list.addItem(QListWidgetItem(ui_icon(icon_name), title))
        self.pages.addWidget(page)

    def _build_appearance_page(self) -> QWidget:
        self.grid_radio = QRadioButton("Miniatúrás (rács)")
        self.list_radio = QRadioButton("Lista")

        if self._settings["view_mode"] == VIEW_LIST:
            self.list_radio.setChecked(True)
        else:
            self.grid_radio.setChecked(True)

        view_box = QGroupBox("Játéklista nézete")
        view_layout = QVBoxLayout(view_box)
        view_layout.addWidget(self.grid_radio)
        view_layout.addWidget(self.list_radio)

        self.dark_radio = QRadioButton("Sötét")
        self.light_radio = QRadioButton("Világos")

        if self._settings["theme"] == THEME_LIGHT:
            self.light_radio.setChecked(True)
        else:
            self.dark_radio.setChecked(True)

        # A Miniatűr nézet csoportosítása (game_grid.py); a fejlécre kattintva összecsukható.
        self.group_radios: dict[str, QRadioButton] = {}
        group_box = QGroupBox("Miniatűr nézet csoportosítása")
        group_layout = QVBoxLayout(group_box)

        for group_mode, label in GROUP_MODES:
            radio = QRadioButton(label)
            radio.setChecked(self._settings["grid_group_by"] == group_mode)
            self.group_radios[group_mode] = radio
            group_layout.addWidget(radio)

        group_hint = QLabel("A csoport fejlécére kattintva a csoport összecsukható.")
        group_hint.setStyleSheet("color: palette(placeholder-text);")
        group_layout.addWidget(group_hint)

        theme_box = QGroupBox("Téma")
        theme_layout = QVBoxLayout(theme_box)
        theme_layout.addWidget(self.dark_radio)
        theme_layout.addWidget(self.light_radio)

        self.glow_check = QCheckBox("Ragyogó, kiemelkedő kijelölés")
        self.glow_check.setToolTip(
            "A kijelölt és a rámutatott játék ragyogó keretet kap és kissé megemelkedik, "
            "a Miniatűr és a Lista nézetben is. Kikapcsolva egyszerű színes keret jelöli."
        )
        self.glow_check.setChecked(self._settings["glow_selection"])
        theme_layout.addWidget(self.glow_check)

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(view_box)
        layout.addWidget(group_box)
        layout.addWidget(theme_box)
        layout.addStretch()

        return page

    def _build_general_page(self) -> QWidget:
        def path_row(title: str, path) -> QWidget:
            row = QWidget()
            row_layout = QVBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 6)

            label = QLabel(f"<b>{title}</b><br>{path}")
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            label.setWordWrap(True)

            button = QPushButton("Mappa megnyitása")
            button.clicked.connect(
                lambda: (
                    Path(path).mkdir(parents=True, exist_ok=True),
                    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))),
                )
            )

            row_layout.addWidget(label)
            row_layout.addWidget(button)
            return row

        box = QGroupBox("Hova kerülnek a játékok és az adatok?")
        box_layout = QVBoxLayout(box)
        box_layout.addWidget(path_row("Wine-prefixek (telepített játékok, mentések)", WINE_PREFIXES_DIR))
        box_layout.addWidget(path_row("Felcsatolt lemezképek (ISO)", APP_DATA_DIR / "mounts"))
        box_layout.addWidget(path_row("A launcher adatai (játéklista, beállítások)", APP_DATA_DIR))

        note = QLabel(
            "Egy telepített játék a prefixén belül a drive_c mappában van "
            "(pl. drive_c/Program Files (x86))."
        )
        note.setWordWrap(True)
        box_layout.addWidget(note)

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(box)
        layout.addStretch()

        return page

    def _build_logging_page(self) -> QWidget:
        # A launcher saját naplója; a játékok naplói a játék Tulajdonságok > Naplók fülén.
        self.log_debug_check = QCheckBox("Hibakeresés mód (minden részlet a naplóba kerül)")
        self.log_debug_check.setChecked(bool(self._settings.get("log_debug")))

        level_note = QLabel(
            "Kikapcsolva csak az alap naplózás megy: a fontos események (indítás, telepítés), "
            "a figyelmeztetések és a hibák. Hibakereséshez kapcsold be, utána érdemes "
            "visszakapcsolni, hogy a napló ne teljen meg felesleges sorokkal."
        )
        level_note.setWordWrap(True)

        level_box = QGroupBox("Részletesség")
        level_layout = QVBoxLayout(level_box)
        level_layout.addWidget(self.log_debug_check)
        level_layout.addWidget(level_note)

        disabled = set(self._settings.get("log_areas_off") or [])
        self.log_area_checks: dict[str, QCheckBox] = {}

        area_box = QGroupBox("Funkciók naplózása")
        area_layout = QVBoxLayout(area_box)

        for key, (label, _prefixes) in LOG_AREAS.items():
            check = QCheckBox(label)
            check.setChecked(key not in disabled)
            self.log_area_checks[key] = check
            area_layout.addWidget(check)

        area_note = QLabel("A kikapcsolt funkciók hibái és figyelmeztetései így is a naplóba kerülnek.")
        area_note.setWordWrap(True)
        area_layout.addWidget(area_note)

        self.log_cleanup_combo = QComboBox()

        for mode in CLEANUP_MODES:
            self.log_cleanup_combo.addItem(CLEANUP_LABELS[mode], mode)

        self.log_cleanup_combo.setCurrentIndex(
            max(0, self.log_cleanup_combo.findData(self._settings.get("log_cleanup")))
        )

        log_box = QGroupBox("Napló törlése")
        log_form = QFormLayout(log_box)
        log_form.addRow("Törlés:", self.log_cleanup_combo)
        log_note = QLabel(
            "A napló a program indításakor törlődik, ha a választott időköz letelt. "
            "Kézzel a Súgó > Napló megnyitása ablakban törölhető. "
            "A játékok naplói a játék Tulajdonságok ablakának Naplók fülén vannak."
        )
        log_note.setWordWrap(True)
        log_form.addRow(log_note)

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(level_box)
        layout.addWidget(area_box)
        layout.addWidget(log_box)
        layout.addStretch()

        return page

    def _build_sound_page(self) -> QWidget:
        self.midi_status_label = QLabel()
        self.midi_status_label.setWordWrap(True)

        self.midi_install_button = QPushButton("MIDI lejátszás támogatás telepítése")
        self.midi_install_button.clicked.connect(self._install_midi)

        self.midi_start_button = QPushButton("Szolgáltatás indítása")
        self.midi_start_button.clicked.connect(self._start_midi)

        self.midi_repair_button = QPushButton("Hang javítása")
        self.midi_repair_button.clicked.connect(self._repair_midi)

        self.midi_stop_button = QPushButton("Szolgáltatás leállítása")
        self.midi_stop_button.clicked.connect(self._stop_midi)

        self.midi_restart_button = QPushButton("Szolgáltatás újraindítása")
        self.midi_restart_button.setToolTip("Ugyanaz, mint: systemctl --user restart fluidsynth")
        self.midi_restart_button.clicked.connect(self._restart_midi)

        self.midi_silence_button = QPushButton("Beragadt hangok elhallgattatása")
        self.midi_silence_button.setToolTip(
            "Ha egy játék vagy lejátszó megszakítása után tovább szól egy hang: "
            "\"minden hang ki\" jelzés, újraindítás nélkül."
        )
        self.midi_silence_button.clicked.connect(self._silence_midi)

        hint = QLabel(
            "Régi játékok (pl. DCCD002) MIDI-zenéjéhez kell. A szolgáltatás FluidSynth-tel "
            "fut a háttérben, a telepítés terminálban történik (a sudo-jelszót ott kell megadni)."
        )
        hint.setWordWrap(True)

        # Hangerő (FluidSynth -g): csúszka és beírható érték, OK-ra érvényesül.
        self._initial_gain = min(midi_service.MAX_GAIN, max(midi_service.MIN_GAIN, midi_service.active_gain()))
        self.midi_gain_slider = QSlider(Qt.Orientation.Horizontal)
        self.midi_gain_slider.setRange(int(midi_service.MIN_GAIN * 10), int(midi_service.MAX_GAIN * 10))
        self.midi_gain_slider.setValue(round(self._initial_gain * 10))
        self.midi_gain_spin = QDoubleSpinBox()
        self.midi_gain_spin.setRange(midi_service.MIN_GAIN, midi_service.MAX_GAIN)
        self.midi_gain_spin.setSingleStep(0.1)
        self.midi_gain_spin.setDecimals(1)
        self.midi_gain_spin.setValue(self._initial_gain)
        self.midi_gain_slider.valueChanged.connect(lambda value: self.midi_gain_spin.setValue(value / 10))
        self.midi_gain_spin.valueChanged.connect(lambda value: self.midi_gain_slider.setValue(round(value * 10)))

        gain_row = QHBoxLayout()
        gain_row.addWidget(QLabel("Hangerő:"))
        gain_row.addWidget(self.midi_gain_slider, 1)
        gain_row.addWidget(self.midi_gain_spin)
        recommended = QLocale().toString(midi_service.DEFAULT_GAIN, "f", 1)
        gain_row.addWidget(QLabel(f"(ajánlott: {recommended})"))

        # Hangkészlet (SoundFont): a telepítettek és a tallózott fájl.
        self._initial_soundfont = midi_service.active_soundfont() or midi_service.configured_soundfont()
        self.midi_soundfont_combo = QComboBox()

        for path in midi_service.available_soundfonts():
            self._add_soundfont_item(path)

        self._add_soundfont_item(self._initial_soundfont)
        self.midi_soundfont_combo.setCurrentIndex(
            max(0, self.midi_soundfont_combo.findData(str(self._initial_soundfont)))
        )
        soundfont_browse = QPushButton("Tallózás…")
        soundfont_browse.clicked.connect(self._browse_soundfont)

        soundfont_row = QHBoxLayout()
        soundfont_row.addWidget(QLabel("Hangkészlet:"))
        soundfont_row.addWidget(self.midi_soundfont_combo, 1)
        soundfont_row.addWidget(soundfont_browse)

        gain_note = QLabel(
            "A hangkészlet a MIDI-zene hangszereinek hangja (SoundFont .sf2/.sf3, vagy a Windows "
            "gm.dls fájlja: a Microsoft GS Wavetable hangzása). "
            "További ingyenes hangkészletek: opl3-soundfont (Sound Blaster FM), "
            f"musescore-general-soundfont csomag. Az OK gombra érvényesül (a szolgáltatás újraindul). {recommended} fölött a "
            "hangosabb részeknél torzulhat."
        )
        gain_note.setWordWrap(True)

        # „MIDI csak játék közben”: a futva maradt FluidSynth foglalja a hangkimenetet (pl.
        # a HDMI-s Soundbart), és egy azt közvetlenül megnyitó lejátszó (mpv) néma marad.
        self.midi_only_playing_check = QCheckBox(
            "MIDI csak játék közben (a játék indításakor elindul, kilépéskor leáll)"
        )
        self.midi_only_playing_check.setToolTip(
            "A játék után futva maradt MIDI-szintetizátor foglalva tartja a hangkimenetet "
            "(pl. a Soundbart), és egy azt közvetlenül használó program – pl. az mpv – "
            "hang nélkül marad. Bekapcsolva a launcher a játék kilépésekor leállítja."
        )
        self.midi_only_playing_check.setChecked(bool(self._settings.get("midi_only_while_playing", True)))

        self._initial_autostart = midi_service.autostart_enabled()
        self.midi_no_autostart_check = QCheckBox(
            "A MIDI-szolgáltatás ne induljon el bejelentkezéskor"
        )
        self.midi_no_autostart_check.setToolTip(
            "A rendszer FluidSynth-szolgáltatása (systemctl --user enable/disable fluidsynth). "
            "Ha bejelentkezéskor elindul, az első játékig foglalhatja a hangkimenetet.\n"
            "A „MIDI csak játék közben” mellett mindig ki van kapcsolva (systemctl --user mask)."
        )
        self.midi_no_autostart_check.setChecked(not self._initial_autostart)
        self._midi_installed = midi_service.is_installed()
        # „MIDI csak játék közben” mellett a bejelentkezéskori indulás mindig ki van kapcsolva.
        self.midi_only_playing_check.toggled.connect(self._sync_midi_autostart_check)
        self._sync_midi_autostart_check(self.midi_only_playing_check.isChecked())

        midi_box = QGroupBox("MIDI")
        midi_layout = QVBoxLayout(midi_box)
        midi_layout.addWidget(self.midi_status_label)
        midi_layout.addWidget(self.midi_only_playing_check)
        midi_layout.addWidget(self.midi_no_autostart_check)
        midi_layout.addLayout(soundfont_row)
        midi_layout.addLayout(gain_row)
        midi_layout.addWidget(gain_note)
        midi_layout.addWidget(self.midi_install_button)
        midi_layout.addWidget(self.midi_repair_button)
        midi_layout.addWidget(self.midi_start_button)
        midi_layout.addWidget(self.midi_stop_button)

        troubleshoot_row = QHBoxLayout()
        troubleshoot_row.addWidget(self.midi_restart_button)
        troubleshoot_row.addWidget(self.midi_silence_button)
        midi_layout.addLayout(troubleshoot_row)
        midi_layout.addWidget(hint)

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(midi_box)
        layout.addStretch()

        return page

    def _sync_midi_autostart_check(self, only_while_playing: bool) -> None:
        if only_while_playing:
            self.midi_no_autostart_check.setChecked(True)

        self.midi_no_autostart_check.setEnabled(self._midi_installed and not only_while_playing)

    def _refresh_midi_status(self) -> None:
        installing = self._install_process is not None and self._install_process.poll() is None

        if self._install_process is not None and not installing:
            # A telepítő terminál bezárult: ha sikerült, azonnal elindítjuk a szolgáltatást.
            self._install_process = None

            if midi_service.is_installed():
                midi_service.start()

        installed = midi_service.is_installed()
        status = midi_service.audio_status() if installed else midi_service.STATUS_STOPPED
        running = status != midi_service.STATUS_STOPPED
        silent = status == midi_service.STATUS_SILENT

        tools = midi_service.tools_installed()

        if installing:
            text = "Telepítés folyamatban a terminálban..."
        elif not installed:
            text = "Nincs telepítve."
        elif silent:
            text = "Telepítve, a szolgáltatás fut, de NEM SZÓL.\n" + SILENT_TEXT
        elif running:
            text = "Telepítve, a szolgáltatás fut."
        else:
            text = "Telepítve, a szolgáltatás nem fut."

        if installed and not tools and not installing:
            text += (
                f"\nHiányzik az {midi_service.TOOLS_PACKAGE} csomag: a játék után beragadt "
                "hangok nem szűnnek meg."
            )

        self.midi_status_label.setText(text)
        self.midi_install_button.setText(
            "MIDI lejátszás támogatás telepítése" if not installed
            else f"Hiányzó csomag telepítése ({midi_service.TOOLS_PACKAGE})"
        )
        self.midi_install_button.setVisible(not installed or not tools)
        self.midi_install_button.setEnabled(not installing)
        self.midi_repair_button.setVisible(installed and silent)
        self.midi_start_button.setVisible(installed)
        self.midi_stop_button.setVisible(installed)
        self.midi_restart_button.setVisible(installed)
        self.midi_restart_button.setEnabled(running)
        self.midi_silence_button.setVisible(installed)
        self.midi_silence_button.setEnabled(running)
        self.midi_start_button.setEnabled(not running)
        self.midi_stop_button.setEnabled(running)

    def _install_midi(self) -> None:
        packages = midi_service.packages_to_install() or midi_service.PACKAGES
        process = install_packages_in_terminal(packages)

        if process is None:
            QMessageBox.warning(
                self,
                "Nincs terminál",
                "Nem található terminálemulátor (Konsole, GNOME Terminal vagy xterm).\n\n"
                "Telepítsd kézzel:\nsudo apt install " + " ".join(packages),
            )
            return

        self._install_process = process
        self._refresh_midi_status()

    def _start_midi(self) -> None:
        if not midi_service.start():
            QMessageBox.warning(
                self,
                "MIDI-szolgáltatás",
                f"A szolgáltatás nem indult el. Részletek: {APP_DATA_DIR / 'fluidsynth.log'}",
            )

        self._refresh_midi_status()

    def _add_soundfont_item(self, path) -> None:
        path = Path(path)

        if self.midi_soundfont_combo.findData(str(path)) != -1:
            return

        try:
            size = f"{path.stat().st_size / (1024 * 1024):.0f} MB"
        except OSError:
            size = "?"

        # A kiegészítő hangkészlet (pl. FluidR3_GS) önmagában nem szól: nem választható.
        if midi_service.is_addon_soundfont(path):
            return

        # Ismert hangkészletek beszédesebb névvel.
        label = _SOUNDFONT_NAMES.get(path.name.lower(), path.stem)
        self.midi_soundfont_combo.addItem(f"{label} ({size})", str(path))
        self.midi_soundfont_combo.setItemData(
            self.midi_soundfont_combo.count() - 1, str(path), Qt.ItemDataRole.ToolTipRole
        )

    def _browse_soundfont(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Hangkészlet (SoundFont) kiválasztása",
            str(Path.home()),
            "Hangkészlet (*.sf2 *.sf3 *.dls *.SF2 *.SF3 *.DLS)",
        )

        if not selected:
            return

        if midi_service.is_addon_soundfont(Path(selected)):
            QMessageBox.information(
                self,
                "Hangkészlet",
                "Ez csak egy kiegészítő hangkészlet (alap hangszerek nélkül), önmagában "
                "nem szól, ezért nem választható.",
            )
            return

        self._add_soundfont_item(selected)
        self.midi_soundfont_combo.setCurrentIndex(self.midi_soundfont_combo.findData(str(Path(selected))))

    def _repair_midi(self) -> None:
        repair_with_dialog(self)
        self._refresh_midi_status()

    def _restart_midi(self) -> None:
        self.status_line.setText("A MIDI-szolgáltatás újraindítása, kis türelmet…")
        self.midi_restart_button.setEnabled(False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        QApplication.processEvents()

        try:
            midi_service.restart()
        except (RuntimeError, OSError) as error:
            logger.warning("%s", error)
            QApplication.restoreOverrideCursor()
            self.status_line.clear()
            QMessageBox.warning(self, "MIDI", str(error))
        else:
            QApplication.restoreOverrideCursor()
            self.status_line.setText("A MIDI-szolgáltatás újraindult.")

        self._refresh_midi_status()

    def _silence_midi(self) -> None:
        if midi_service.silence():
            self.status_line.setText("A beragadt hangok elhallgattatva.")
        else:
            QMessageBox.warning(
                self, "MIDI",
                "A \"minden hang ki\" jelzés nem ment el (fut a FluidSynth, és telepítve van "
                "az alsa-utils aseqsend parancsa?). Próbáld a szolgáltatás újraindítását.",
            )

    def _stop_midi(self) -> None:
        if not midi_service.stop():
            QMessageBox.warning(self, "MIDI-szolgáltatás", "A szolgáltatás nem állt le.")

        self._refresh_midi_status()

    def _accept(self) -> None:
        self._settings["view_mode"] = VIEW_LIST if self.list_radio.isChecked() else VIEW_GRID
        self._settings["theme"] = THEME_LIGHT if self.light_radio.isChecked() else THEME_DARK
        self._settings["glow_selection"] = self.glow_check.isChecked()
        self._settings["grid_group_by"] = next(
            (mode for mode, radio in self.group_radios.items() if radio.isChecked()), "none"
        )
        self._settings["log_cleanup"] = self.log_cleanup_combo.currentData()
        self._settings["log_debug"] = self.log_debug_check.isChecked()
        self._settings["log_areas_off"] = [
            key for key, check in self.log_area_checks.items() if not check.isChecked()
        ]

        # A napló törlésekor (a logger) a log_cleared_at időközben változhatott.
        current = load_settings()
        self._settings["log_cleared_at"] = current.get("log_cleared_at")
        gain = round(self.midi_gain_spin.value(), 1)
        soundfont = str(self.midi_soundfont_combo.currentData() or "")
        self._settings["midi_gain"] = gain
        self._settings["midi_soundfont"] = soundfont
        self._settings["midi_only_while_playing"] = self.midi_only_playing_check.isChecked()
        save_settings(self._settings)

        want_autostart = not self.midi_no_autostart_check.isChecked()

        if (
            self._midi_installed
            and want_autostart != self._initial_autostart
            and not midi_service.set_autostart(want_autostart)
        ):
            QMessageBox.warning(
                self, "MIDI-szolgáltatás",
                "A bejelentkezéskori indulás módosítása nem sikerült (lásd a naplót).",
            )
        apply_log_settings(self._settings)

        # A ténylegesen érvényes értékekkel hasonlít: a Debian-szolgáltatás -g nélkül 0.2-n szól,
        # akkor is, ha a csúszka (a launcher alapértéke) 1.0-t mutat.
        gain_changed = gain != round(midi_service.active_gain(), 1)
        soundfont_changed = bool(soundfont) and Path(soundfont) != Path(self._initial_soundfont)

        # A MIDI-beállítás csendben érvényesül; csak hiba esetén jön üzenet.
        if midi_service.is_installed() and (gain_changed or soundfont_changed):
            # Az újraindítás pár másodperc: az állapotsor jelzi, miért nem zárul be azonnal.
            self.status_line.setText("A MIDI-szolgáltatás újraindítása, kis türelmet…")
            self._button_box.setEnabled(False)
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            QApplication.processEvents()

            try:
                midi_service.apply_settings(
                    gain=gain if gain_changed else None,
                    soundfont=soundfont if soundfont_changed else None,
                )
            except (RuntimeError, OSError) as error:
                QApplication.restoreOverrideCursor()
                logger.warning("A MIDI-beállítás nem sikerült: %s", error)
                QMessageBox.warning(self, "MIDI", f"A MIDI-beállítás nem sikerült:\n\n{error}")
            else:
                QApplication.restoreOverrideCursor()

        self.accept()

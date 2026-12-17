from __future__ import annotations

import subprocess
from pathlib import Path

from PySide6.QtCore import QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication, QPixmap, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QGroupBox,
    QPlainTextEdit,
    QScrollArea,
    QTabWidget,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStyle,
    QVBoxLayout,
    QWidget,
)


from apps.core import crack_installer, game_logs, prefix_isolation
from apps.core.game_store import is_demo, set_demo
from apps.core.wine_game_finder import find_game_candidates
from apps.core.wine_settings import (
    game_slug,
    tool_env_for_game,
    wine_launcher,
    wine_prefix_path,
)
from apps.ui.crack_dialog import CrackCopyDialog
from apps.ui.game_discs_tab import GameDiscsTab
from apps.ui.game_exe_picker import choose_game_exe
from apps.ui.game_saves_tab import GameSavesTab
from apps.ui.icon_browser_dialog import IconBrowserDialog
from apps.ui.wine_settings_editor import WineSettingsEditor


class IconPreview(QWidget):
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(260, 110)

        self._label = QLabel()
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setFixedSize(250, 100)
        self._label.setObjectName("iconPreviewLabel")
        self._label.setStyleSheet(
            """
            QLabel#iconPreviewLabel {
                border: 1px solid rgba(128, 128, 128, 90);
                border-radius: 8px;
                background: palette(base);
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._label, alignment=Qt.AlignmentFlag.AlignCenter)

        self.set_icon_path(None)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

        super().mousePressEvent(event)

    def set_icon_path(self, icon_path: str | None) -> None:
        if icon_path and Path(icon_path).exists():
            pixmap = QPixmap(icon_path)

            if not pixmap.isNull():
                scaled = pixmap.scaled(
                    230,
                    92,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._label.setPixmap(scaled)
                return

        empty_file_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        self._label.setPixmap(empty_file_icon.pixmap(64, 64))


class GamePropertiesDialog(QDialog):
    def __init__(self, game: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setWindowTitle("Tulajdonságok")
        self.setMinimumSize(700, 480)

        self._original_game = dict(game)
        self._is_wine = str(game.get("type", "")).lower() == "wine"
        self._icon_path: str | None = self._get_value(game, "icon_path", "icon", "icon_file")

        self.name_edit = QLineEdit()
        self.name_edit.setText(self._get_value(game, "name", "title") or "")

        self.demo_checkbox = QCheckBox("Demó verzió")
        self.demo_checkbox.setChecked(is_demo(game))

        # Wine- és lemezes játéknál a prefix / felcsatolási mappa neve a kiadástól is
        # függ, ezért utólagos átállítással elveszne a telepített játék.
        if self._is_wine or game.get("iso_path"):
            self.demo_checkbox.setEnabled(False)
            self.demo_checkbox.setToolTip(
                "Wine- és lemezes játéknál a kiadás csak felvételkor állítható, "
                "mert a játék mappája ehhez kötődik."
            )
        else:
            self.demo_checkbox.setToolTip(
                "A demó a listában „(Demó)” jelölést kap; így a teljes verzió azonos névvel is felvehető."
            )

        self.description_edit = QPlainTextEdit()
        self.description_edit.setPlaceholderText(
            "Rövid leírás, ez jelenik meg a kártya alján.\n"
            "pl.: A Duke Nukem 3D egy first-person shooter videójáték"
        )
        self.description_edit.setPlainText(str(game.get("description", "") or ""))
        self.description_edit.setFixedHeight(84)

        self.launch_type_edit = QLineEdit()
        self.launch_type_edit.setReadOnly(True)
        self.launch_type_edit.setText(
            self._get_value(game, "type", "launcher_type", "launch_type") or "native"
        )

        self.executable_edit = QLineEdit()
        self.executable_edit.setText(
            self._get_value(game, "executable_path", "executable", "exec_path", "path") or ""
        )

        self.browse_executable_button = QPushButton("Tallózás...")
        self.browse_executable_button.clicked.connect(self._choose_executable)

        self.open_folder_button = QPushButton("Mappa tallózása")
        self.open_folder_button.setToolTip("Megnyitja a játék mappáját a fájlkezelőben")
        self.open_folder_button.clicked.connect(self._open_game_folder)

        self.rescan_executable_button = QPushButton("Játék .exe újrakeresése")
        self.rescan_executable_button.clicked.connect(self._rescan_executable)
        self.rescan_executable_button.setVisible(self._is_wine)

        crack = dict(game.get("crack") or {})

        self.crack_source_edit = QLineEdit(str(crack.get("source", "") or ""))
        self.crack_source_edit.setPlaceholderText("Üresen: a játék telepítő ISO-ja; vagy ISO / mappa tallózással")
        self.crack_subfolder_edit = QLineEdit(str(crack.get("subfolder", "") or ""))
        self.crack_subfolder_edit.setPlaceholderText("Üresen: a program megkeresi (pl. PROPHET)")
        self.crack_target_edit = QLineEdit(str(crack.get("target", "") or ""))
        self.crack_target_edit.setPlaceholderText("Alapból a játék mappája (pl. ...Crytek/Crysis)")

        self.crack_iso_button = QPushButton("ISO...")
        self.crack_iso_button.clicked.connect(self._choose_crack_iso)
        self.crack_folder_button = QPushButton("Mappa...")
        self.crack_folder_button.clicked.connect(self._choose_crack_folder)
        self.crack_target_button = QPushButton("Mappa...")
        self.crack_target_button.clicked.connect(self._choose_crack_target)

        self.crack_copy_button = QPushButton("Fájlok másolása...")
        self.crack_copy_button.clicked.connect(self._copy_crack)
        self.crack_restore_button = QPushButton("Eredeti fájlok visszaállítása...")
        self.crack_restore_button.clicked.connect(self._restore_crack)

        self.icon_preview = IconPreview()
        self.icon_preview.clicked.connect(self._choose_icon)

        self.icon_path_label = QLabel()
        self.icon_path_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.icon_path_label.setWordWrap(True)

        self.browse_icon_button = QPushButton("Ikontallózó...")
        self.browse_icon_button.clicked.connect(self._choose_icon)

        self.create_desktop_shortcut_checkbox = QCheckBox("Parancsikon az asztalon")
        self.create_desktop_shortcut_checkbox.setChecked(
            self._shortcut_exists(game, "desktop_icon_path")
        )

        self.create_menu_shortcut_checkbox = QCheckBox("Megjelenítés az alkalmazásmenüben")
        self.create_menu_shortcut_checkbox.setChecked(self._shortcut_exists(game, "desktop_path"))

        # Wine fül (csak Windows-os játéknál)
        self.wine_editor: WineSettingsEditor | None = None

        if self._is_wine:
            self.wine_editor = WineSettingsEditor()
            self.wine_editor.load(dict(game.get("wine_settings") or {}))
            self.wine_editor.show_game_info(game)

            self.prefix_label = QLabel(
                f"Wine-prefix (itt van a telepített játék):\n{wine_prefix_path(game)}"
            )
            self.prefix_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.prefix_label.setWordWrap(True)

            self.winecfg_button = QPushButton("Wine-konfiguráció megnyitása (winecfg)")
            self.winecfg_button.clicked.connect(self._open_winecfg)

            self.isolation_label = QLabel()
            self.isolation_label.setWordWrap(True)
            self.isolation_button = QPushButton("Prefix elszigetelése...")
            self.isolation_button.clicked.connect(self._isolate_prefix)
            self._refresh_isolation_status()

        # Naplók fül (minden játéknál: a Wine és a DOSBox kimenete is ide kerül)
        self.logging_checkbox = QCheckBox("Naplózás ehhez a játékhoz")
        self.logging_checkbox.setChecked(game_logs.logging_enabled(game))
        self.logging_checkbox.setToolTip(
            "A telepítés és a játék közbeni Wine / DOSBox kimenete naplófájlba kerül. "
            "Nagy lehet, ezért kikapcsolható."
        )

        self.dxvk_verbose_checkbox = QCheckBox("Részletes DXVK-napló (információs sorok is)")
        self.dxvk_verbose_checkbox.setChecked(bool(game.get(game_logs.DXVK_VERBOSE_KEY)))
        self.dxvk_verbose_checkbox.setToolTip(
            "Alapból a DXVK csak a figyelmeztetéseket és a hibákat írja a naplóba. "
            "Hibakereséshez kapcsold be: ekkor a grafikus eszköz teljes leírása is bekerül."
        )
        self.dxvk_verbose_checkbox.setVisible(self._is_wine)
        self.dxvk_verbose_checkbox.setEnabled(self.logging_checkbox.isChecked())
        self.logging_checkbox.toggled.connect(self.dxvk_verbose_checkbox.setEnabled)

        self.log_combo = QComboBox()
        self.log_combo.currentIndexChanged.connect(self._show_selected_log)

        self.log_path_edit = QLineEdit()
        self.log_path_edit.setReadOnly(True)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        monospace = QFont("monospace")
        monospace.setStyleHint(QFont.StyleHint.Monospace)
        self.log_view.setFont(monospace)

        self.log_refresh_button = QPushButton("Frissítés")
        self.log_refresh_button.clicked.connect(self._reload_logs)
        self.log_folder_button = QPushButton("Mappa megnyitása")
        self.log_folder_button.clicked.connect(self._open_log_folder)
        self.log_delete_button = QPushButton("Napló törlése...")
        self.log_delete_button.clicked.connect(self._delete_selected_log)

        # Mentések fül: a még nem mentett indítófájllal számol (nem Wine-os játéknál
        # a relatív helyek ehhez viszonyítanak).
        self.saves_tab = GameSavesTab(
            lambda: dict(self._original_game, executable_path=self.executable_edit.text().strip())
        )

        # Lemez fül (csak Windows-os játéknál): ISO-k / mappák, felcsatolás, ISO készítése.
        self.discs_tab: GameDiscsTab | None = None

        if self._is_wine:
            # A mappanevek (felcsatolás, prefix) a mentett névhez kötődnek, nem a szerkesztetthez.
            self.discs_tab = GameDiscsTab(game, lambda: self._original_game)

        self._update_icon_preview()
        self._build_ui()
        self._fit_to_content()

    # --- méret -------------------------------------------------------------

    # A tartalmon kívüli rész: fülsáv, gombsor és margók (kb.).
    CHROME_HEIGHT = 125

    def _target_height(self, available: int) -> int:
        """Az Általános fül tartalmának magassága + a keret, a képernyő magasságáig."""

        wanted = self._general_content.sizeHint().height() + self.CHROME_HEIGHT
        return max(self.minimumHeight(), min(wanted, int(available * 0.92)))

    def _fit_to_content(self) -> None:
        screen = self.screen() or QGuiApplication.primaryScreen()
        available = screen.availableGeometry().height() if screen is not None else 1000
        self.resize(max(self.minimumWidth(), 760), self._target_height(available))

    # --- felépítés ---------------------------------------------------------

    def _build_ui(self) -> None:
        tabs = QTabWidget()
        tabs.addTab(self._build_general_tab(), "Általános")

        if self._is_wine:
            tabs.addTab(self._build_wine_tab(), "Wine")

        if self.discs_tab is not None:
            tabs.addTab(self.discs_tab, "Lemez")

        tabs.addTab(self.saves_tab, "Mentések")

        tabs.addTab(self._build_logs_tab(), "Naplók")

        cancel_button = QPushButton("Mégse")
        cancel_button.clicked.connect(self.reject)

        save_button = QPushButton("Mentés")
        save_button.setDefault(True)
        save_button.clicked.connect(self._accept_if_valid)

        buttons_layout = QHBoxLayout()
        buttons_layout.addStretch(1)
        buttons_layout.addWidget(cancel_button)
        buttons_layout.addWidget(save_button)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)
        main_layout.addWidget(tabs, 1)
        main_layout.addLayout(buttons_layout)

    def _build_general_tab(self) -> QWidget:
        info_box = QGroupBox("Játék")
        info_form = QFormLayout(info_box)
        info_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        info_form.addRow("Név:", self.name_edit)
        info_form.addRow("", self.demo_checkbox)
        info_form.addRow("Leírás:", self.description_edit)
        info_form.addRow("Indítás típusa:", self.launch_type_edit)

        executable_layout = QHBoxLayout()
        executable_layout.addWidget(self.executable_edit, stretch=1)
        executable_layout.addWidget(self.browse_executable_button)
        info_form.addRow("Elérési út:", executable_layout)
        info_form.addRow("", self.rescan_executable_button)
        info_form.addRow("", self.open_folder_button)

        icon_box = QGroupBox("Ikon")
        icon_layout = QVBoxLayout(icon_box)
        icon_layout.addWidget(self.icon_preview, alignment=Qt.AlignmentFlag.AlignCenter)
        icon_layout.addWidget(self.icon_path_label)
        icon_layout.addWidget(self.browse_icon_button, alignment=Qt.AlignmentFlag.AlignCenter)

        shortcuts_box = QGroupBox("Parancsikonok")
        shortcuts_layout = QVBoxLayout(shortcuts_box)
        shortcuts_layout.addWidget(self.create_desktop_shortcut_checkbox)
        shortcuts_layout.addWidget(self.create_menu_shortcut_checkbox)

        crack_box = QGroupBox("Crack / javítófájlok")
        crack_form = QFormLayout(crack_box)

        source_layout = QHBoxLayout()
        source_layout.addWidget(self.crack_source_edit, stretch=1)
        source_layout.addWidget(self.crack_iso_button)
        source_layout.addWidget(self.crack_folder_button)
        crack_form.addRow("Forrás:", source_layout)
        crack_form.addRow("Mappa a forrásban:", self.crack_subfolder_edit)

        target_layout = QHBoxLayout()
        target_layout.addWidget(self.crack_target_edit, stretch=1)
        target_layout.addWidget(self.crack_target_button)
        crack_form.addRow("Cél (játékmappa):", target_layout)

        crack_buttons = QHBoxLayout()
        crack_buttons.addWidget(self.crack_copy_button)
        crack_buttons.addWidget(self.crack_restore_button)
        crack_buttons.addStretch(1)
        crack_form.addRow("", crack_buttons)

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(info_box)
        layout.addWidget(crack_box)
        layout.addWidget(icon_box)
        layout.addWidget(shortcuts_box)
        layout.addStretch(1)

        # Görgethető, hogy kis képernyőn se nyomódjon össze a tartalom; az ablak alapmérete
        # a tartalom magassága (lásd _fit_to_content).
        self._general_content = tab

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(tab)

        return scroll

    def _build_wine_tab(self) -> QWidget:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.addWidget(self.wine_editor)
        layout.addWidget(self.winecfg_button)
        layout.addWidget(self.prefix_label)

        isolation_box = QGroupBox("Saját mappáid elszigetelése")
        isolation_layout = QVBoxLayout(isolation_box)
        isolation_layout.addWidget(self.isolation_label)
        isolation_layout.addWidget(self.isolation_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(isolation_box)
        layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(content)

        return scroll

    # --- prefix elszigetelése ---------------------------------------------

    def _refresh_isolation_status(self) -> None:
        prefix = wine_prefix_path(self._original_game)
        links = prefix_isolation.linked_folders(prefix)

        if prefix_isolation.user_dir(prefix) is None:
            text, enabled = "A prefix még nem jött létre.", False
        elif links:
            names = ", ".join(sorted(links))
            text = (
                f"Ezek a prefix-mappák a saját mappáidra mutatnak: {names}. "
                "A játék beállításai és mentései így a saját mappáidba (pl. ~/Dokumentumok) "
                "kerülnek, és a prefix törlése után is ott maradnak."
            )
            enabled = True
        else:
            text, enabled = (
                "A prefix el van szigetelve: a játék beállításai és mentései a prefixben vannak.",
                False,
            )

        self.isolation_label.setText(text)
        self.isolation_button.setEnabled(enabled)

    def _isolate_prefix(self) -> None:
        from apps.core.game_files import DRIVE_PREFIX, keep_paths_for

        prefix = wine_prefix_path(self._original_game)
        keep = [path for path in keep_paths_for(self._original_game) if not path.startswith(DRIVE_PREFIX)]
        note = (
            "\n\nA profil megőrzendő fájljait átmásolom a prefixbe:\n" + "\n".join(keep)
            if keep
            else ""
        )

        answer = QMessageBox.question(
            self,
            "Prefix elszigetelése",
            "A prefix Dokumentumok, Asztal stb. mappái ezután nem a saját mappáidra mutatnak, "
            "hanem a prefixen belüli, saját mappák lesznek. A saját mappáidból semmi nem törlődik."
            + note
            + "\n\nFolytatod?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        isolated = prefix_isolation.isolate_prefix(prefix, keep)
        self._refresh_isolation_status()
        QMessageBox.information(
            self,
            "Prefix elszigetelése",
            "Elszigetelt mappák: " + ", ".join(isolated) if isolated else "Nem volt mit elszigetelni.",
        )

    # Ennyit töltünk be egy naplóból (a vége számít); a Wine-napló több száz MB is lehet.
    LOG_VIEW_LIMIT = 2 * 1024 * 1024

    def _build_logs_tab(self) -> QWidget:
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.addRow("", self.logging_checkbox)

        if self._is_wine:
            form.addRow("", self.dxvk_verbose_checkbox)
        form.addRow("Napló kiválasztása:", self.log_combo)
        form.addRow("Naplófájl helye:", self.log_path_edit)

        buttons = QHBoxLayout()
        buttons.addWidget(self.log_refresh_button)
        buttons.addWidget(self.log_folder_button)
        buttons.addWidget(self.log_delete_button)
        buttons.addStretch(1)

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addLayout(form)
        layout.addWidget(QLabel("Napló tartalma:"))
        layout.addWidget(self.log_view, 1)
        layout.addLayout(buttons)

        self._reload_logs()
        return tab

    def _reload_logs(self) -> None:
        selected = self.log_combo.currentData()
        logs = game_logs.list_logs(self._original_game)

        self.log_combo.blockSignals(True)
        self.log_combo.clear()

        for log in logs:
            self.log_combo.addItem(log.label, str(log.path))

        index = self.log_combo.findData(selected) if selected else -1
        self.log_combo.setCurrentIndex(index if index >= 0 else (0 if logs else -1))
        self.log_combo.blockSignals(False)

        self.log_combo.setEnabled(bool(logs))
        self.log_delete_button.setEnabled(bool(logs))
        self._show_selected_log()

    def _show_selected_log(self, _index: int = -1) -> None:
        path_text = self.log_combo.currentData()

        if not path_text:
            self.log_path_edit.setText(str(game_logs.game_log_dir(self._original_game)))
            self.log_view.setPlainText(
                "Ehhez a játékhoz még nincs napló.\n\n"
                "A telepítés és minden indítás külön naplófájlba kerül, ha a naplózás be van kapcsolva."
                if self.logging_checkbox.isChecked()
                else "A naplózás ennél a játéknál ki van kapcsolva."
            )
            return

        path = Path(path_text)
        self.log_path_edit.setText(str(path))

        try:
            size = path.stat().st_size

            with path.open("rb") as handle:
                if size > self.LOG_VIEW_LIMIT:
                    handle.seek(size - self.LOG_VIEW_LIMIT)

                text = handle.read().decode("utf-8", errors="replace")
        except OSError as error:
            self.log_view.setPlainText(f"Nem sikerült beolvasni a naplót:\n\n{error}")
            return

        if size > self.LOG_VIEW_LIMIT:
            text = (
                f"[A napló {size // (1024 * 1024)} MB, csak az utolsó "
                f"{self.LOG_VIEW_LIMIT // (1024 * 1024)} MB látszik. "
                "A teljes fájl a Mappa megnyitása gombbal érhető el.]\n\n" + text
            )

        self.log_view.setPlainText(text)
        self.log_view.moveCursor(QTextCursor.MoveOperation.End)

    def _open_log_folder(self) -> None:
        folder = game_logs.game_log_dir(self._original_game)
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _delete_selected_log(self) -> None:
        path_text = self.log_combo.currentData()

        if not path_text:
            return

        answer = QMessageBox.question(
            self,
            "Napló törlése",
            f"Törlöd ezt a naplót?\n\n{self.log_combo.currentText()}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer == QMessageBox.StandardButton.Yes:
            game_logs.delete_log(Path(path_text))
            self._reload_logs()

    # --- adatok ------------------------------------------------------------

    def data(self) -> dict:
        updated_game = dict(self._original_game)

        updated_game["name"] = self.name_edit.text().strip()
        set_demo(updated_game, self.demo_checkbox.isChecked())
        updated_game["description"] = self.description_edit.toPlainText().strip()
        updated_game["executable_path"] = self.executable_edit.text().strip()
        updated_game["icon_path"] = self._icon_path or ""

        crack = {
            "source": self.crack_source_edit.text().strip(),
            "subfolder": self.crack_subfolder_edit.text().strip(),
            "target": self.crack_target_edit.text().strip(),
        }

        if any(crack.values()):
            updated_game["crack"] = crack
        else:
            updated_game.pop("crack", None)

        if self.wine_editor is not None:
            updated_game["wine_settings"] = self.wine_editor.settings()

        updated_game[game_logs.LOGGING_KEY] = self.logging_checkbox.isChecked()

        if self._is_wine:
            updated_game[game_logs.DXVK_VERBOSE_KEY] = self.dxvk_verbose_checkbox.isChecked()

        if self.discs_tab is not None:
            self.discs_tab.apply_to(updated_game)

        self.saves_tab.apply_to(updated_game)

        # Az indítás típusát szándékosan nem módosítjuk.
        return updated_game

    def should_create_desktop_shortcut(self) -> bool:
        return self.create_desktop_shortcut_checkbox.isChecked()

    def should_create_menu_shortcut(self) -> bool:
        return self.create_menu_shortcut_checkbox.isChecked()

    @staticmethod
    def _shortcut_exists(game: dict, *keys: str) -> bool:
        for key in keys:
            value = str(game.get(key, "") or "").strip()

            if not value:
                continue

            if Path(value).expanduser().exists():
                return True

        return False

    # --- crack / javítófájlok ------------------------------------------------

    def _choose_crack_iso(self) -> None:
        start = self.crack_source_edit.text().strip() or str(Path.home())
        path, _ = QFileDialog.getOpenFileName(
            self, "Lemezkép kiválasztása", start, "Lemezképek (*.iso *.img *.bin);;Minden fájl (*)"
        )

        if path:
            self.crack_source_edit.setText(path)

    def _choose_crack_folder(self) -> None:
        start = self.crack_source_edit.text().strip() or str(Path.home())
        path = QFileDialog.getExistingDirectory(self, "Mappa kiválasztása", start)

        if path:
            self.crack_source_edit.setText(path)

    def _choose_crack_target(self) -> None:
        start = self._crack_target() or Path.home()
        path = QFileDialog.getExistingDirectory(self, "A játék mappája", str(start))

        if path:
            self.crack_target_edit.setText(path)

    def _crack_source(self) -> str:
        """A megadott forrás; üresen a játék telepítő ISO-ja."""

        text = self.crack_source_edit.text().strip()

        if text:
            return text

        for key in ("iso_path", "installer_path"):
            value = str(self._original_game.get(key, "") or "").strip()

            if value.lower().endswith((".iso", ".img")) and Path(value).expanduser().is_file():
                return value

        return ""

    def _crack_target(self) -> Path | None:
        text = self.crack_target_edit.text().strip()

        if text:
            return Path(text).expanduser()

        drive = wine_prefix_path(self._original_game) / "drive_c" if self._is_wine else None
        game = dict(self._original_game, executable_path=self.executable_edit.text().strip())
        return crack_installer.default_target(game, drive)

    def _copy_crack(self) -> None:
        source = self._crack_source()
        target = self._crack_target()

        if not source:
            QMessageBox.information(
                self, "Crack", "Add meg a forrást (ISO vagy mappa), a játékhoz nincs telepítő ISO."
            )
            return

        if target is None or not target.is_dir():
            QMessageBox.information(
                self, "Crack", "A cél (játékmappa) nem található. Add meg a Cél mezőben."
            )
            return

        slug = game_slug(self._original_game)

        try:
            subfolder = self.crack_subfolder_edit.text()

            with crack_installer.open_source(source, subfolder, slug) as root:
                if not subfolder.strip():
                    root = crack_installer.auto_root(root, target)

                items = crack_installer.plan_copy(root, target)

                if not items:
                    QMessageBox.information(self, "Crack", "A forrásban nincs másolandó fájl.")
                    return

                notes = crack_installer.read_notes(items)

                if CrackCopyDialog(items, notes, target, self).exec() != QDialog.Accepted:
                    return

                replaced, added = crack_installer.apply_copy(items, target)
        except (crack_installer.CrackError, OSError) as error:
            QMessageBox.warning(self, "Crack", f"A másolás nem sikerült:\n\n{error}")
            return

        QMessageBox.information(
            self,
            "Crack",
            f"Kész: {replaced} fájl felülírva (az eredeti .orig néven megmaradt), {added} új fájl.",
        )

    def _restore_crack(self) -> None:
        target = self._crack_target()

        if target is None or not crack_installer.has_backup(target):
            QMessageBox.information(
                self, "Crack", "Ebben a mappában nincs visszaállítható másolat."
            )
            return

        answer = QMessageBox.question(
            self,
            "Eredeti fájlok visszaállítása",
            f"Visszaállítod az eredeti fájlokat, és törlöd a bemásolt újakat?\n\n{target}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            restored, removed = crack_installer.restore_originals(target)
        except OSError as error:
            QMessageBox.warning(self, "Crack", f"A visszaállítás nem sikerült:\n\n{error}")
            return

        QMessageBox.information(
            self, "Crack", f"Visszaállítva: {restored} fájl, eltávolítva: {removed} bemásolt fájl."
        )

    def _game_folder(self) -> Path | None:
        """
        A játék mappája. Wine-os játéknál a Program Files alatti kiadói/játék mappa
        (pl. .../Program Files (x86)/Crytek), egyébként az indítófájl mappája.
        """

        text = self.executable_edit.text().strip()

        if not text:
            return None

        executable = Path(text).expanduser()

        if self._is_wine:
            drive = wine_prefix_path(self._original_game) / "drive_c"

            try:
                parts = executable.relative_to(drive).parts
            except ValueError:
                parts = ()

            if len(parts) >= 3 and parts[0].lower() in ("program files", "program files (x86)"):
                folder = drive / parts[0] / parts[1]

                if folder.is_dir():
                    return folder

        return executable.parent if executable.parent.is_dir() else None

    def _open_game_folder(self) -> None:
        folder = self._game_folder()

        if folder is None:
            QMessageBox.information(
                self,
                "Mappa tallózása",
                "A játék mappája nem található (nincs megadva indítófájl, vagy nem létezik a mappa).",
            )
            return

        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            QMessageBox.warning(self, "Mappa tallózása", f"A mappa nem nyitható meg:\n\n{folder}")

    def _open_winecfg(self) -> None:
        """A játék Wine-prefixének saját beállítóablaka (winecfg)."""

        if not wine_prefix_path(self._original_game).is_dir():
            QMessageBox.information(
                self,
                "Wine-konfiguráció",
                "Ennek a játéknak még nincs Wine-prefixe, ezért nincs mit megnyitni.",
            )
            return

        try:
            subprocess.Popen(
                [*wine_launcher(self._original_game), "winecfg"],
                env=tool_env_for_game(self._original_game),
            )
        except OSError as error:
            QMessageBox.warning(
                self, "Wine-konfiguráció", f"A winecfg nem indítható (a Wine telepítve van?):\n\n{error}"
            )

    def _choose_executable(self) -> None:
        current_path = self.executable_edit.text().strip()
        start_dir = str(Path(current_path).parent) if current_path else str(Path.home())

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Elérési út kiválasztása",
            start_dir,
            "Programfájlok (*.exe *.sh *.bat *.com);;Minden fájl (*)",
        )

        if file_path:
            self.executable_edit.setText(file_path)

    def _rescan_executable(self) -> None:
        # A prefix a játék eredeti nevéből számolódik, ezért nem az épp átírt névből.
        prefix = wine_prefix_path(self._original_game)

        if not prefix.is_dir():
            QMessageBox.warning(
                self,
                "Nincs Wine-prefix",
                "Ehhez a játékhoz nem található Wine-prefix, így nincs mit keresni.\n\n"
                f"{prefix}",
            )
            return

        candidates = find_game_candidates(
            prefix, settings=self._original_game.get("wine_settings")
        )
        chosen = choose_game_exe(self, prefix, candidates)

        if chosen:
            self.executable_edit.setText(chosen)

    def _choose_icon(self) -> None:
        dialog = IconBrowserDialog(self._icon_path, self, game_name=self.name_edit.text().strip())

        if dialog.exec() != QDialog.Accepted:
            return

        chosen = dialog.selected_path()

        if chosen is None:
            return

        self._icon_path = chosen or None
        self._update_icon_preview()

    def _update_icon_preview(self) -> None:
        self.icon_preview.set_icon_path(self._icon_path)

        if self._icon_path:
            self.icon_path_label.setText(self._icon_path)
            self.icon_path_label.show()
        else:
            self.icon_path_label.clear()
            self.icon_path_label.hide()

    def _accept_if_valid(self) -> None:
        name = self.name_edit.text().strip()
        executable_path = self.executable_edit.text().strip()

        if not name:
            QMessageBox.warning(self, "Hiányzó név", "Add meg a játék nevét.")
            return

        if not executable_path:
            QMessageBox.warning(
                self,
                "Hiányzó elérési út",
                "Add meg a játék indítófájlját vagy elérési útját.",
            )
            return

        if not Path(executable_path).exists():
            answer = QMessageBox.question(
                self,
                "Nem létező elérési út",
                "A megadott elérési út nem található.\n\nÍgy is elmented?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )

            if answer != QMessageBox.StandardButton.Yes:
                return

        self.accept()

    @staticmethod
    def _get_value(data: dict, *keys: str) -> str | None:
        for key in keys:
            value = data.get(key)

            if value:
                return str(value)

        return None

from __future__ import annotations

import subprocess
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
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


from apps.core.wine_game_finder import find_game_candidates
from apps.core.wine_settings import wine_env_for_game, wine_prefix_path
from apps.ui.game_exe_picker import choose_game_exe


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
                border: 1px solid #b8b8b8;
                border-radius: 4px;
                background: #f7f7f7;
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
                    64,
                    64,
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
        self.setMinimumWidth(680)

        self._original_game = dict(game)
        self._icon_path: str | None = self._get_value(
            game,
            "icon_path",
            "icon",
            "icon_file",
        )

        self.name_edit = QLineEdit()
        self.name_edit.setText(self._get_value(game, "name", "title") or "")

        self.launch_type_edit = QLineEdit()
        self.launch_type_edit.setReadOnly(True)
        self.launch_type_edit.setText(
            self._get_value(
                game,
                "type",
                "launcher_type",
                "launch_type",
            )
            or "native"
        )

        self.executable_edit = QLineEdit()
        self.executable_edit.setText(
            self._get_value(
                game,
                "executable_path",
                "executable",
                "exec_path",
                "path",
            )
            or ""
        )

        self.browse_executable_button = QPushButton("Tallózás...")
        self.browse_executable_button.clicked.connect(self._choose_executable)

        self.rescan_executable_button = QPushButton("Játék .exe újrakeresése")
        self.rescan_executable_button.clicked.connect(self._rescan_executable)
        self.rescan_executable_button.setVisible(
            self.launch_type_edit.text().strip().lower() == "wine"
        )

        self.prefix_label = QLabel(f"Wine-prefix (itt van a telepített játék):\n{wine_prefix_path(game)}")
        self.prefix_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.prefix_label.setWordWrap(True)
        self.prefix_label.setVisible(self.launch_type_edit.text().strip().lower() == "wine")

        self.winecfg_button = QPushButton("Wine-konfiguráció megnyitása (winecfg)")
        self.winecfg_button.clicked.connect(self._open_winecfg)
        self.winecfg_button.setVisible(
            self.launch_type_edit.text().strip().lower() == "wine"
        )

        self.fullscreen_checkbox = QCheckBox("Teljes képernyő (Wine, virtuális asztal nélkül)")
        self.fullscreen_checkbox.setChecked(
            bool((game.get("wine_settings") or {}).get("fullscreen"))
        )
        self.fullscreen_checkbox.setVisible(
            self.launch_type_edit.text().strip().lower() == "wine"
        )

        self.gamescope_checkbox = QCheckBox(
            "Skálázás teljes képernyőre (gamescope, Wayland alatt kis felbontású játékhoz)"
        )
        self.gamescope_checkbox.setChecked(
            bool((game.get("wine_settings") or {}).get("gamescope"))
        )
        self.gamescope_checkbox.setVisible(
            self.launch_type_edit.text().strip().lower() == "wine"
        )

        # A játék saját felbontása: a gamescope ekkora képet skáláz a képernyőre.
        self.resolution_combo = QComboBox()
        self.resolution_combo.setEditable(True)
        self.resolution_combo.addItems(
            ["auto", "640x480", "800x600", "1024x768", "1280x720", "1280x960", "1920x1080"]
        )
        self.resolution_combo.setCurrentText(
            str((game.get("wine_settings") or {}).get("resolution", "1024x768"))
        )
        self.resolution_combo.setVisible(
            self.launch_type_edit.text().strip().lower() == "wine"
        )

        self.icon_preview = IconPreview()
        self.icon_preview.clicked.connect(self._choose_icon)

        self.icon_path_label = QLabel()
        self.icon_path_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_path_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.icon_path_label.setWordWrap(True)

        self.browse_icon_button = QPushButton("Ikon módosítása...")
        self.browse_icon_button.clicked.connect(self._choose_icon)

        # checkbox szöveg, és kezdő állapot:
        self.create_desktop_shortcut_checkbox = QCheckBox(
            "Parancsikon az asztalon"
        )
        self.create_desktop_shortcut_checkbox.setChecked(
            self._shortcut_exists(game, "desktop_icon_path")
        )

        self.create_menu_shortcut_checkbox = QCheckBox(
            "Megjelenítés az alkalmazásmenüben"
        )
        self.create_menu_shortcut_checkbox.setChecked(
            self._shortcut_exists(game, "desktop_path")
        )

        self._update_icon_preview()
        self._build_ui()

    def _build_ui(self) -> None:
        main_layout = QVBoxLayout(self)

        form_layout = QFormLayout()
        form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        form_layout.addRow("Név:", self.name_edit)
        form_layout.addRow("Indítás típusa:", self.launch_type_edit)

        executable_layout = QHBoxLayout()
        executable_layout.addWidget(self.executable_edit, stretch=1)
        executable_layout.addWidget(self.browse_executable_button)

        form_layout.addRow("Elérési út:", executable_layout)
        form_layout.addRow("", self.rescan_executable_button)
        form_layout.addRow("", self.winecfg_button)
        form_layout.addRow("", self.prefix_label)
        form_layout.addRow("", self.fullscreen_checkbox)
        form_layout.addRow("", self.gamescope_checkbox)
        form_layout.addRow("Játék felbontása:", self.resolution_combo)

        main_layout.addLayout(form_layout)

        main_layout.addSpacing(14)

        main_layout.addWidget(QLabel("Ikon:"))
        main_layout.addWidget(self.icon_preview, alignment=Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(self.icon_path_label)
        main_layout.addWidget(
            self.browse_icon_button,
            alignment=Qt.AlignmentFlag.AlignCenter,
        )

        main_layout.addSpacing(14)

        shortcuts_label = QLabel("Parancsikonok:")
        main_layout.addWidget(shortcuts_label)
        main_layout.addWidget(self.create_desktop_shortcut_checkbox)
        main_layout.addWidget(self.create_menu_shortcut_checkbox)

        main_layout.addStretch(1)

        cancel_button = QPushButton("Mégse")
        cancel_button.clicked.connect(self.reject)

        save_button = QPushButton("Mentés")
        save_button.setDefault(True)
        save_button.clicked.connect(self._accept_if_valid)

        buttons_layout = QHBoxLayout()
        buttons_layout.addStretch(1)
        buttons_layout.addWidget(cancel_button)
        buttons_layout.addWidget(save_button)

        main_layout.addLayout(buttons_layout)

    def data(self) -> dict:
        updated_game = dict(self._original_game)

        updated_game["name"] = self.name_edit.text().strip()
        updated_game["executable_path"] = self.executable_edit.text().strip()
        updated_game["icon_path"] = self._icon_path or ""

        if self.fullscreen_checkbox.isVisible() or self.launch_type_edit.text().strip().lower() == "wine":
            wine_settings = dict(updated_game.get("wine_settings") or {})
            wine_settings["fullscreen"] = self.fullscreen_checkbox.isChecked()
            wine_settings["gamescope"] = self.gamescope_checkbox.isChecked()

            resolution = self.resolution_combo.currentText().strip().lower().replace(" ", "")
            width, _, height = resolution.partition("x")

            if resolution == "auto":
                wine_settings["resolution"] = "auto"
            elif width.isdigit() and height.isdigit():
                wine_settings["resolution"] = f"{width}x{height}"
            updated_game["wine_settings"] = wine_settings

        # Az indítás típusát szándékosan nem módosítjuk.
        # Csak megjelenítjük readonly mezőben.
        return updated_game

    def should_create_desktop_shortcut(self) -> bool:
        return self.create_desktop_shortcut_checkbox.isChecked()



    @staticmethod
    def _shortcut_exists(game: dict, *keys: str) -> bool:
        for key in keys:
            value = str(game.get(key, "") or "").strip()

            if not value:
                continue

            if Path(value).expanduser().exists():
                return True

        return False



    def should_create_menu_shortcut(self) -> bool:
        return self.create_menu_shortcut_checkbox.isChecked()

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
            subprocess.Popen(["winecfg"], env=wine_env_for_game(self._original_game))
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

        candidates = find_game_candidates(prefix)
        chosen = choose_game_exe(self, prefix, candidates)

        if chosen:
            self.executable_edit.setText(chosen)

    def _choose_icon(self) -> None:
        start_dir = (
            str(Path(self._icon_path).parent)
            if self._icon_path
            else str(Path.home())
        )

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Ikon kiválasztása",
            start_dir,
            "Ikonok és képek (*.ico *.png *.jpg *.jpeg *.svg);;Minden fájl (*)",
        )

        if not file_path:
            return

        self._icon_path = file_path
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

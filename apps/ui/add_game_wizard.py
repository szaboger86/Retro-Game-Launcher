import re
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWizard,
    QWizardPage,
    QWidget,
    QComboBox,
)

from apps.core.wine_profiles import profile_choices, settings_for_profile, suggest_profile


class IntroPage(QWizardPage):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.setTitle("Új játék hozzáadása")
        self.setSubTitle("Ez a varázsló segít új játékot felvenni a launcher listájába.")

        label = QLabel(
            "A játék a launcher saját listájába kerül.\n\n"
            "A befejezésnél külön eldöntheted, hogy szeretnél-e "
            "Linux alkalmazásmenübe kerülő indítóikont is létrehozni."
        )
        label.setWordWrap(True)

        layout = QVBoxLayout()
        layout.addWidget(label)
        self.setLayout(layout)


class GameDataPage(QWizardPage):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.setTitle("Játék adatai")
        self.setSubTitle("Add meg a játék nevét, indítófájlját, ikonját és indítási típusát.")

        self.name_edit = QLineEdit()
        self.executable_edit = QLineEdit()
        self.icon_edit = QLineEdit()

        self.runner_combo = QComboBox()
        self.runner_combo.addItem("Natív / közvetlen indítás", "native")
        self.runner_combo.addItem("DOSBox", "dosbox")
        self.runner_combo.addItem("Wine", "wine")
        self.runner_combo.addItem("Egyedi parancs", "custom")

        self._runner_manually_set = False
        self.runner_combo.activated.connect(self._mark_runner_manually_set)

        self.wine_hint_label = QLabel(
            "Windows-os (.exe) játéknál a Wine indítás automatikusan "
            "beállításra kerül, a szükséges beállításokkal együtt - "
            "ezzel nem kell külön foglalkoznod."
        )
        self.wine_hint_label.setWordWrap(True)
        self.wine_hint_label.hide()

        self.profile_combo = QComboBox()

        for profile_id, label in profile_choices():
            self.profile_combo.addItem(label, profile_id)

        self.profile_label = QLabel("Wine-profil:")
        self._profile_manually_set = False
        self.profile_combo.activated.connect(self._mark_profile_manually_set)
        self.profile_combo.hide()
        self.profile_label.hide()

        self.installer_checkbox = QCheckBox(
            "Ez egy telepítő - telepítés után keresse meg a valódi játékot"
        )
        self.installer_checkbox.hide()

        executable_button = QPushButton("Tallózás…")
        executable_button.clicked.connect(self._browse_executable)

        icon_button = QPushButton("Tallózás…")
        icon_button.clicked.connect(self._browse_icon)

        executable_row = QWidget()
        executable_layout = QVBoxLayout()
        executable_layout.setContentsMargins(0, 0, 0, 0)
        executable_layout.addWidget(self.executable_edit)
        executable_layout.addWidget(executable_button)
        executable_row.setLayout(executable_layout)

        icon_row = QWidget()
        icon_layout = QVBoxLayout()
        icon_layout.setContentsMargins(0, 0, 0, 0)
        icon_layout.addWidget(self.icon_edit)
        icon_layout.addWidget(icon_button)
        icon_row.setLayout(icon_layout)

        layout = QFormLayout()
        layout.addRow("Játék neve:", self.name_edit)
        layout.addRow("Indítófájl:", executable_row)
        layout.addRow("Ikonfájl:", icon_row)
        layout.addRow("Indítási típus:", self.runner_combo)

        layout.addRow(self.profile_label, self.profile_combo)
        layout.addRow("", self.wine_hint_label)
        layout.addRow("", self.installer_checkbox)

        self.setLayout(layout)

        self.executable_edit.textChanged.connect(self._maybe_auto_select_wine)
        self.name_edit.textChanged.connect(self._maybe_suggest_profile)
        self.runner_combo.currentIndexChanged.connect(self._update_profile_visibility)

    def _mark_profile_manually_set(self, _index):
        self._profile_manually_set = True

    def _update_profile_visibility(self, *_args):
        is_wine = self.runner_combo.currentData() == "wine"
        self.profile_combo.setVisible(is_wine)
        self.profile_label.setVisible(is_wine)
        self._maybe_suggest_profile()

    def _maybe_suggest_profile(self, *_args):
        if self._profile_manually_set:
            return

        suggested = suggest_profile(
            self.name_edit.text(), Path(self.executable_edit.text().strip()).name
        )
        index = self.profile_combo.findData(suggested)

        if index != -1:
            self.profile_combo.setCurrentIndex(index)

    def is_iso(self) -> bool:
        return self.executable_edit.text().strip().lower().endswith(".iso")


    def _mark_runner_manually_set(self, _index):
        self._runner_manually_set = True
        self.wine_hint_label.hide()
        self._update_installer_checkbox()

    def _maybe_auto_select_wine(self, text):
        if self._runner_manually_set:
            return

        if text.strip().lower().endswith((".exe", ".iso")):
            wine_index = self.runner_combo.findData("wine")

            if wine_index != -1:
                self.runner_combo.setCurrentIndex(wine_index)
                self.wine_hint_label.show()
        else:
            self.wine_hint_label.hide()

        self._update_installer_checkbox()

    def _update_installer_checkbox(self):
        """Wine + .exe esetén megjelenik; telepítőnek tűnő fájlnévnél be is van pipálva."""

        executable = self.executable_edit.text().strip()
        is_wine_exe = (
            self.runner_combo.currentData() == "wine"
            and executable.lower().endswith((".exe", ".iso"))
        )

        was_hidden = self.installer_checkbox.isHidden()
        self.installer_checkbox.setVisible(is_wine_exe)

        if is_wine_exe and was_hidden:
            looks_like_installer = executable.lower().endswith(".iso") or bool(
                re.search(r"(setup|install|telep)", Path(executable).name, re.IGNORECASE)
            )
            self.installer_checkbox.setChecked(looks_like_installer)

    def _browse_executable(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Indítófájl kiválasztása",
            str(Path.home()),
        )

        if file_path:
            self.executable_edit.setText(file_path)

    def _browse_icon(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Ikonfájl kiválasztása",
            str(Path.home()),
            "Képfájlok (*.png *.jpg *.jpeg *.svg *.ico);;Minden fájl (*)",
        )

        if file_path:
            self.icon_edit.setText(file_path)

    def validatePage(self):
        name = self.name_edit.text().strip()
        executable_path = self.executable_edit.text().strip()
        runner = self.runner_combo.currentData()

        if not name:
            QMessageBox.warning(
                self,
                "Hiányzó név",
                "Add meg a játék nevét."
            )
            return False

        if not executable_path:
            QMessageBox.warning(
                self,
                "Hiányzó indítófájl",
                "Válassz indítófájlt a játékhoz."
            )
            return False

        if not Path(executable_path).exists():
            QMessageBox.warning(
                self,
                "Nem található indítófájl",
                "A megadott indítófájl nem található."
            )
            return False

        if runner == "native" and executable_path.lower().endswith((".exe", ".bat", ".com")):
            QMessageBox.warning(
                self,
                "Gyanús indítási típus",
                "DOS-os vagy Windows-os indítófájlt választottál, "
                "de az indítási típus natívra van állítva.\n\n"
                "DOS-os játékhoz válaszd a DOSBox típust."
            )
            return False

        return True


class FinishPage(QWizardPage):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.setTitle("Befejezés")
        self.setSubTitle("A játék felvételre kész.")

        label = QLabel(
            "A Befejezés gombra kattintva a játék bekerül a launcher saját listájába.\n\n"
            "Ha szeretnéd, külön indítóikon is létrehozható hozzá az alkalmazásmenübe."
        )
        label.setWordWrap(True)

        self.create_menu_icon_checkbox = QCheckBox(
            "Indítóikon létrehozása az alkalmazásmenübe"
        )
        self.create_menu_icon_checkbox.setChecked(False)



        self.create_desktop_icon_checkbox = QCheckBox(
            "Asztali ikon létrehozása"
        )
        self.create_desktop_icon_checkbox.setChecked(False)

        layout = QVBoxLayout()
        layout.addWidget(label)
        layout.addWidget(self.create_menu_icon_checkbox)
        self.setLayout(layout)
        layout.addWidget(self.create_desktop_icon_checkbox)


class AddGameWizard(QWizard):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.setWindowTitle("Új játék hozzáadása")

        self.intro_page = IntroPage()
        self.game_data_page = GameDataPage()
        self.finish_page = FinishPage()

        self.addPage(self.intro_page)
        self.addPage(self.game_data_page)
        self.addPage(self.finish_page)

        self.setOption(QWizard.NoBackButtonOnStartPage, True)

    def get_game_data(self):
        game_type = self.game_data_page.runner_combo.currentData()

        game_data = {
            "name": self.game_data_page.name_edit.text().strip(),
            "executable_path": self.game_data_page.executable_edit.text().strip(),
            "icon_path": self.game_data_page.icon_edit.text().strip(),
            "type": game_type,
            "desktop_path": "",
        }

        if game_type == "wine":
            game_data["wine_settings"] = settings_for_profile(
                self.game_data_page.profile_combo.currentData()
            )
            game_data["is_installer"] = self.game_data_page.installer_checkbox.isChecked()

            if self.game_data_page.is_iso():
                # ISO-ból telepítés: a lemezkép útvonalát külön is eltároljuk,
                # hogy a játék később (lemezellenőrzéshez) újra felcsatolható legyen.
                game_data["iso_path"] = game_data["executable_path"]
                game_data["is_installer"] = True

        return game_data

    def should_create_menu_icon(self):
        return self.finish_page.create_menu_icon_checkbox.isChecked()

    def should_create_desktop_icon(self):
        return self.finish_page.create_desktop_icon_checkbox.isChecked()

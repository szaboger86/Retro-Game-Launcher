from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
    QWizard,
    QWizardPage,
)

from apps.core.iso_mount import IsoMountError, find_installer, mount_iso, mount_point_for, unmount_iso
from apps.core.wine_profiles import profile_choices, settings_for_profile, suggest_profile
from apps.core.wine_settings import _slugify


# A varázsló első oldalán választható játéktípusok:
# (azonosító, cím, leírás)
GAME_KINDS = [
    (
        "standalone",
        "Önálló exe",
        "Telepítés nélkül futtatható játék (natív Linux program vagy Windows .exe).",
    ),
    (
        "installer",
        "Telepítős játék",
        "Telepítőt kell lefuttatni (pl. Need for Speed .iso, 3D Ultra Pinball .exe). "
        "A telepítés után a launcher megkeresi a valódi játékot.",
    ),
    (
        "cd",
        "Játék CD",
        "A lemezkép (.iso) felcsatolódik, a lemezen lévő program a megfelelő "
        "Wine-profillal indul (pl. DCCD002).",
    ),
    (
        "dosbox",
        "DOSBox",
        "DOS-os játék, amit DOSBox futtat (többnyire .exe).",
    ),
]


class TypePage(QWizardPage):
    """1. oldal: milyen játékot szeretnél hozzáadni?"""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setTitle("Új játék hozzáadása")
        self.setSubTitle("Milyen játékot szeretnél felvenni?")

        self._group = QButtonGroup(self)
        self._buttons: dict[str, QRadioButton] = {}

        layout = QVBoxLayout()

        for kind, title, description in GAME_KINDS:
            button = QRadioButton(title)
            button.setStyleSheet("font-weight: bold;")
            self._group.addButton(button)
            self._buttons[kind] = button

            description_label = QLabel(description)
            description_label.setWordWrap(True)
            description_label.setContentsMargins(24, 0, 0, 8)

            layout.addWidget(button)
            layout.addWidget(description_label)

        layout.addStretch()
        self.setLayout(layout)

        self._buttons["standalone"].setChecked(True)

    def selected_kind(self) -> str:
        for kind, button in self._buttons.items():
            if button.isChecked():
                return kind

        return "standalone"


class GameDataPage(QWizardPage):
    """2. oldal: a játék adatai; a mezők a választott típustól függnek."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setTitle("Játék adatai")

        self.name_edit = QLineEdit()
        self.executable_edit = QLineEdit()
        self.disc_exe_edit = QLineEdit()
        self.icon_edit = QLineEdit()

        self.runner_combo = QComboBox()
        self.runner_combo.addItem("Natív / közvetlen indítás", "native")
        self.runner_combo.addItem("Wine", "wine")
        self.runner_combo.addItem("Egyedi parancs", "custom")

        self._runner_manually_set = False
        self.runner_combo.activated.connect(self._mark_runner_manually_set)

        self.profile_combo = QComboBox()

        for profile_id, label in profile_choices():
            self.profile_combo.addItem(label, profile_id)

        self._profile_manually_set = False
        self.profile_combo.activated.connect(self._mark_profile_manually_set)

        self.hint_label = QLabel()
        self.hint_label.setWordWrap(True)

        self.executable_label = QLabel()
        self.disc_exe_label = QLabel("Indítófájl a lemezen:")
        self.runner_label = QLabel("Indítási típus:")
        self.profile_label = QLabel("Wine-profil:")

        executable_button = QPushButton("Tallózás…")
        executable_button.clicked.connect(self._browse_executable)

        icon_button = QPushButton("Tallózás…")
        icon_button.clicked.connect(self._browse_icon)

        executable_row = QWidget()
        executable_layout = QVBoxLayout(executable_row)
        executable_layout.setContentsMargins(0, 0, 0, 0)
        executable_layout.addWidget(self.executable_edit)
        executable_layout.addWidget(executable_button)

        icon_row = QWidget()
        icon_layout = QVBoxLayout(icon_row)
        icon_layout.setContentsMargins(0, 0, 0, 0)
        icon_layout.addWidget(self.icon_edit)
        icon_layout.addWidget(icon_button)

        self.form = QFormLayout()
        self.form.addRow("Játék neve:", self.name_edit)
        self.form.addRow(self.executable_label, executable_row)
        self.form.addRow(self.disc_exe_label, self.disc_exe_edit)
        self.form.addRow("Ikonfájl:", icon_row)
        self.form.addRow(self.runner_label, self.runner_combo)
        self.form.addRow(self.profile_label, self.profile_combo)
        self.form.addRow("", self.hint_label)

        self.setLayout(self.form)

        self.executable_edit.textChanged.connect(self._on_executable_changed)
        self.name_edit.textChanged.connect(self._maybe_suggest_profile)

    # --- a típus alapján igazított oldal -------------------------------

    def kind(self) -> str:
        return self.wizard().type_page.selected_kind()

    def initializePage(self) -> None:
        kind = self.kind()

        labels = {
            "standalone": ("Indítófájl:", "Ha .exe-t választasz, a Wine automatikusan beállításra kerül."),
            "installer": (
                "Telepítő (.exe vagy .iso):",
                "A telepítő a játék saját Wine-prefixében fut. Telepítés után a launcher "
                "megkeresi a játék .exe fájlját.",
            ),
            "cd": (
                "Lemezkép (.iso):",
                "Az ISO indításkor felcsatolódik (R: meghajtó), és a lemezen lévő program "
                "indul. A lemezen lévő indítófájlt a launcher megpróbálja kitalálni.",
            ),
            "dosbox": ("Indítófájl (DOS):", "A játékot a DOSBox futtatja."),
        }
        label, hint = labels[kind]

        self.setSubTitle(dict((k, t) for k, t, _d in GAME_KINDS)[kind] + " - add meg a játék adatait.")
        self.executable_label.setText(label)
        self.hint_label.setText(hint)

        is_standalone = kind == "standalone"
        self.runner_label.setVisible(is_standalone)
        self.runner_combo.setVisible(is_standalone)
        self.disc_exe_label.setVisible(kind == "cd")
        self.disc_exe_edit.setVisible(kind == "cd")

        self._update_profile_visibility()

    def runner(self) -> str:
        kind = self.kind()

        if kind in ("installer", "cd"):
            return "wine"

        if kind == "dosbox":
            return "dosbox"

        return self.runner_combo.currentData()

    def _update_profile_visibility(self) -> None:
        is_wine = self.runner() == "wine"
        self.profile_combo.setVisible(is_wine)
        self.profile_label.setVisible(is_wine)
        self._maybe_suggest_profile()

    def _mark_runner_manually_set(self, _index) -> None:
        self._runner_manually_set = True
        self._update_profile_visibility()

    def _mark_profile_manually_set(self, _index) -> None:
        self._profile_manually_set = True

    def _maybe_suggest_profile(self, *_args) -> None:
        if self._profile_manually_set:
            return

        suggested = suggest_profile(
            self.name_edit.text(), Path(self.executable_edit.text().strip()).name
        )
        index = self.profile_combo.findData(suggested)

        if index != -1:
            self.profile_combo.setCurrentIndex(index)

    def _on_executable_changed(self, text: str) -> None:
        text = text.strip()

        if (
            self.kind() == "standalone"
            and not self._runner_manually_set
            and text.lower().endswith(".exe")
        ):
            self.runner_combo.setCurrentIndex(self.runner_combo.findData("wine"))
            self._update_profile_visibility()

        self._maybe_suggest_profile()

        if self.kind() == "cd" and text.lower().endswith(".iso") and Path(text).is_file():
            self._prefill_disc_executable(text)

    def _prefill_disc_executable(self, iso_path: str) -> None:
        """Ideiglenesen felcsatolja az ISO-t, és kitalálja a lemezen lévő indítófájlt."""

        probe = mount_point_for("_probe")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

        try:
            mounted = mount_iso(iso_path, probe)
            found = find_installer(mounted)

            if found is not None and not self.disc_exe_edit.text().strip():
                self.disc_exe_edit.setText(found.relative_to(mounted).as_posix())
        except (IsoMountError, ValueError, OSError):
            pass
        finally:
            unmount_iso(probe)
            QApplication.restoreOverrideCursor()

    # --- tallózás --------------------------------------------------------

    def _browse_executable(self) -> None:
        kind = self.kind()
        file_filter = "Minden fájl (*)"

        if kind == "cd":
            file_filter = "Lemezképek (*.iso);;Minden fájl (*)"
        elif kind == "installer":
            file_filter = "Telepítők és lemezképek (*.exe *.iso);;Minden fájl (*)"

        file_path, _ = QFileDialog.getOpenFileName(
            self, "Fájl kiválasztása", str(Path.home()), file_filter
        )

        if file_path:
            self.executable_edit.setText(file_path)

    def _browse_icon(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Ikonfájl kiválasztása",
            str(Path.home()),
            "Képfájlok (*.png *.jpg *.jpeg *.svg *.ico);;Minden fájl (*)",
        )

        if file_path:
            self.icon_edit.setText(file_path)

    # --- ellenőrzés ------------------------------------------------------

    def validatePage(self) -> bool:
        kind = self.kind()
        name = self.name_edit.text().strip()
        path = self.executable_edit.text().strip()
        is_iso = path.lower().endswith(".iso")

        def warn(title: str, text: str) -> bool:
            QMessageBox.warning(self, title, text)
            return False

        if not name:
            return warn("Hiányzó név", "Add meg a játék nevét.")

        if not path:
            return warn("Hiányzó fájl", "Válassz fájlt a játékhoz.")

        if not Path(path).exists():
            return warn("Nem található fájl", "A megadott fájl nem található.")

        if kind == "cd":
            if not is_iso:
                return warn("Nem lemezkép", "A Játék CD típushoz .iso fájl kell.")

            if not self.disc_exe_edit.text().strip():
                return warn(
                    "Hiányzó indítófájl",
                    "Add meg, melyik fájl indítsa a játékot a lemezen (pl. DCCD002.exe).",
                )

        if kind in ("standalone", "dosbox") and is_iso:
            return warn(
                "Lemezkép",
                "ISO-hoz válaszd a Telepítős játék vagy a Játék CD típust.",
            )

        if kind == "standalone" and (
            self.runner() == "native" and path.lower().endswith((".exe", ".bat", ".com"))
        ):
            return warn(
                "Gyanús indítási típus",
                "DOS-os vagy Windows-os indítófájlt választottál, de az indítási típus "
                "natívra van állítva.\n\nWindows-os játékhoz válaszd a Wine, DOS-oshoz "
                "a DOSBox típust.",
            )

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

        self.create_menu_icon_checkbox = QCheckBox("Indítóikon létrehozása az alkalmazásmenübe")
        self.create_menu_icon_checkbox.setChecked(False)

        self.create_desktop_icon_checkbox = QCheckBox("Asztali ikon létrehozása")
        self.create_desktop_icon_checkbox.setChecked(False)

        layout = QVBoxLayout()
        layout.addWidget(label)
        layout.addWidget(self.create_menu_icon_checkbox)
        layout.addWidget(self.create_desktop_icon_checkbox)
        self.setLayout(layout)


class AddGameWizard(QWizard):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.setWindowTitle("Új játék hozzáadása")

        self.type_page = TypePage()
        self.game_data_page = GameDataPage()
        self.finish_page = FinishPage()

        self.addPage(self.type_page)
        self.addPage(self.game_data_page)
        self.addPage(self.finish_page)

        self.setOption(QWizard.NoBackButtonOnStartPage, True)

    def kind(self) -> str:
        return self.type_page.selected_kind()

    def get_game_data(self):
        page = self.game_data_page
        kind = self.kind()
        game_type = page.runner()
        path = page.executable_edit.text().strip()
        name = page.name_edit.text().strip()

        game_data = {
            "name": name,
            "executable_path": path,
            "icon_path": page.icon_edit.text().strip(),
            "type": game_type,
            "desktop_path": "",
        }

        if game_type == "wine":
            game_data["wine_settings"] = settings_for_profile(page.profile_combo.currentData())

        if kind == "installer":
            game_data["is_installer"] = True

            if path.lower().endswith(".iso"):
                # Az ISO útvonalát külön is eltároljuk, hogy a játék később
                # (lemezellenőrzéshez) újra felcsatolható legyen.
                game_data["iso_path"] = path

        if kind == "cd":
            relative = page.disc_exe_edit.text().strip().lstrip("/")
            game_data["iso_path"] = path
            game_data["disc_executable"] = relative
            # A felcsatolási pont játékonként állandó, így az útvonal indításkor érvényes.
            game_data["executable_path"] = str(mount_point_for(_slugify(name)) / relative)

        return game_data

    def should_create_menu_icon(self):
        return self.finish_page.create_menu_icon_checkbox.isChecked()

    def should_create_desktop_icon(self):
        return self.finish_page.create_desktop_icon_checkbox.isChecked()

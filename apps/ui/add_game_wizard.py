from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QLabel,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
    QWizard,
    QWizardPage,
)

from apps.core.app_settings import load_settings, save_settings
from apps.core.dos_game_finder import dos_game_dirs, find_dos_executable, find_dos_game
from apps.core.iso_mount import IsoMountError, find_installer, mount_iso, mount_point_for, unmount_iso
from apps.core.wine_profiles import (
    disc_executable_for_profile,
    DEFAULT_PROFILE_ID,
    profile_choices,
    settings_for_profile,
    suggest_profile,
)
from apps.core.game_store import load_games, same_identity, set_demo
from apps.core.wine_settings import game_slug
from apps.ui.icon_browser_dialog import IconBrowserDialog
from apps.ui.wine_settings_editor import WineSettingsEditor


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
    (
        "dos_folder",
        "DOS-játékok egész mappából",
        "A DOS-os játékok gyűjtőmappájának (pl. ~/Games/DOS) minden almappája egy játék: "
        "egyszerre felveszi őket, az indítófájlokat a launcher keresi meg.",
    ),
]

# A varázsló ezzel az eredménnyel zárul, ha a "DOS-játékok egész mappából" típust választották:
# ilyenkor a mappás felvétel ablaka nyílik meg helyette.
DOS_FOLDER_RESULT = 2


class TypePage(QWizardPage):
    """1. oldal: milyen játékot szeretnél hozzáadni?"""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setTitle("Új játék hozzáadása")
        # Az alcím a fejlécben, az elválasztó vonal fölött jelenik meg. A fejléc magassága két
        # sorra van rögzítve, ezért a sárga "doboz" egy rövid, színezett második sor (a QLabel
        # rich textje itt szegélyt / belső margót nem ad). A színek rögzítettek, mint a Wine-adatlap
        # tippjénél, hogy sötét témán is olvasható legyen.
        self.setSubTitle(
            "Milyen játékot szeretnél felvenni?<br>"
            '<span style="background-color: #fff3bf; color: #4a3b00;">'
            "&nbsp;💡 <b>Tipp:</b> ismeretlen játékhoz: <b>Eszközök &gt; Játék kipróbálása...</b>&nbsp;"
            "</span>"
        )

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

    def validatePage(self) -> bool:
        if self.selected_kind() == "dos_folder":
            # A QWizard.done() bezárás előtt újra meghívná ezt a validatePage-et (végtelen
            # rekurzió), ezért a QDialog.done() zár, a validatePage visszatérése után.
            wizard = self.wizard()
            QTimer.singleShot(0, lambda: QDialog.done(wizard, DOS_FOLDER_RESULT))
            return False

        return True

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
        self.demo_checkbox = QCheckBox("Demó verzió")
        self.demo_checkbox.setToolTip(
            "Ugyanaz a játék teljes és demó változatban is felvehető azonos névvel; "
            "a demó a listában „(Demó)” jelölést kap."
        )
        self.description_edit = QPlainTextEdit()
        self.description_edit.setPlaceholderText(
            "Rövid leírás, ez jelenik meg a kártya alján (nem kötelező).\n"
            "pl.: A Duke Nukem 3D egy first-person shooter videójáték"
        )
        self.description_edit.setFixedHeight(72)
        self.executable_edit = QLineEdit()
        self.disc_exe_edit = QLineEdit()
        self.icon_edit = QLineEdit()

        self.runner_combo = QComboBox()
        self.runner_combo.addItem("Natív / közvetlen indítás", "native")
        self.runner_combo.addItem("Wine", "wine")
        self.runner_combo.addItem("Egyedi parancs", "custom")

        self._runner_manually_set = False
        self.runner_combo.activated.connect(self._mark_runner_manually_set)

        self.hint_label = QLabel()
        self.hint_label.setWordWrap(True)

        self.executable_label = QLabel()
        self.disc_exe_label = QLabel("Indítófájl a lemezen:")
        self.runner_label = QLabel("Indítási típus:")

        executable_button = QPushButton("Tallózás…")
        executable_button.clicked.connect(self._browse_executable)

        # DOS-os játéknál elég a játék mappáját kiválasztani, az indítófájlt a launcher keresi meg.
        self.folder_button = QPushButton("Mappa…")
        self.folder_button.setToolTip(
            "A játék mappájának kiválasztása; a launcher megkeresi benne az indítófájlt."
        )
        self.folder_button.clicked.connect(self._choose_dos_folder)

        # A név alapján automatikusan kitöltött indítófájl (amíg kézzel nem írják át).
        self._auto_executable = ""
        self.name_edit.editingFinished.connect(self._auto_find_dos_executable)

        icon_button = QPushButton("Ikontallózó…")
        icon_button.clicked.connect(self._browse_icon)

        executable_row = QWidget()
        executable_layout = QVBoxLayout(executable_row)
        executable_layout.setContentsMargins(0, 0, 0, 0)
        executable_layout.addWidget(self.executable_edit)
        executable_buttons = QHBoxLayout()
        executable_buttons.setContentsMargins(0, 0, 0, 0)
        executable_buttons.addWidget(executable_button, 1)
        executable_buttons.addWidget(self.folder_button, 1)
        executable_layout.addLayout(executable_buttons)

        # DOS-os játéknál: mit talált a launcher a név / a mappa alapján.
        self.dos_status_label = QLabel()
        self.dos_status_label.hide()
        executable_layout.addWidget(self.dos_status_label)

        icon_row = QWidget()
        icon_layout = QVBoxLayout(icon_row)
        icon_layout.setContentsMargins(0, 0, 0, 0)
        icon_layout.addWidget(self.icon_edit)
        icon_layout.addWidget(icon_button)

        self.form = QFormLayout()
        self.form.addRow("Játék neve:", self.name_edit)
        self.form.addRow("", self.demo_checkbox)
        self.form.addRow("Leírás:", self.description_edit)
        self.form.addRow(self.executable_label, executable_row)
        self.form.addRow(self.disc_exe_label, self.disc_exe_edit)
        self.extra_discs_label = QLabel("További lemezek:")
        self.extra_discs_row = self._build_extra_discs_row()
        self.form.addRow(self.extra_discs_label, self.extra_discs_row)
        self.form.addRow("Ikonfájl:", icon_row)
        self.form.addRow(self.runner_label, self.runner_combo)
        self.form.addRow("", self.hint_label)

        self.setLayout(self.form)

        self.executable_edit.textChanged.connect(self._on_executable_changed)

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
            "dosbox": ("Indítófájl (DOS):", self._dos_hint()),
        }
        label, hint = labels[kind]

        self.setSubTitle(dict((k, t) for k, t, _d in GAME_KINDS)[kind] + " - add meg a játék adatait.")
        self.executable_label.setText(label)
        self.hint_label.setText(hint)

        self.folder_button.setVisible(kind == "dosbox")

        if kind != "dosbox":
            self._show_dos_status("", ok=True)

        if kind == "dosbox":
            self._auto_find_dos_executable()

        is_standalone = kind == "standalone"
        self.runner_label.setVisible(is_standalone)
        self.runner_combo.setVisible(is_standalone)
        self.disc_exe_label.setVisible(kind == "cd")
        self.disc_exe_edit.setVisible(kind == "cd")
        self.extra_discs_label.setVisible(kind == "installer")
        self.extra_discs_row.setVisible(kind == "installer")

    # --- több lemezes telepítő -------------------------------------------

    def _build_extra_discs_row(self) -> QWidget:
        self.extra_discs_list = QListWidget()
        self.extra_discs_list.setMaximumHeight(84)
        self.extra_discs_list.setToolTip(
            "Több lemezes telepítőnél (CD2, CD3 / DVD2 ...) add meg a többi lemez ISO-ját "
            "sorrendben. Telepítés közben a telepítési ablakban lehet közöttük váltani."
        )

        add_button = QPushButton("Lemez hozzáadása…")
        add_button.clicked.connect(self._add_extra_discs)

        remove_button = QPushButton("Eltávolítás")
        remove_button.clicked.connect(self._remove_extra_disc)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.addWidget(add_button)
        buttons.addWidget(remove_button)
        buttons.addStretch(1)

        row = QWidget()
        layout = QVBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.extra_discs_list)
        layout.addLayout(buttons)
        return row

    def _add_extra_discs(self) -> None:
        main_iso = self.executable_edit.text().strip()
        start_dir = str(Path(main_iso).parent) if main_iso else str(Path.home())

        paths, _ = QFileDialog.getOpenFileNames(
            self, "További lemezek kiválasztása", start_dir, "Lemezképek (*.iso);;Minden fájl (*)"
        )

        # Egyszerre kijelölt fájlok név szerint (CD2, CD3 ...) kerülnek a végére.
        for path in sorted(paths, key=str.casefold):
            self.extra_discs_list.addItem(path)

    def _remove_extra_disc(self) -> None:
        for item in self.extra_discs_list.selectedItems() or [self.extra_discs_list.currentItem()]:
            if item is not None:
                self.extra_discs_list.takeItem(self.extra_discs_list.row(item))

    def extra_discs(self) -> list[str]:
        return [
            self.extra_discs_list.item(row).text().strip()
            for row in range(self.extra_discs_list.count())
            if self.extra_discs_list.item(row).text().strip()
        ]

    def runner(self) -> str:
        kind = self.kind()

        if kind in ("installer", "cd"):
            return "wine"

        if kind == "dosbox":
            return "dosbox"

        return self.runner_combo.currentData()

    def _mark_runner_manually_set(self, _index) -> None:
        self._runner_manually_set = True

    def nextId(self) -> int:
        """A Wine-konfigurációs oldal csak Wine-os játéknál jön."""

        wizard = self.wizard()

        if self.runner() == "wine":
            return wizard.wine_page_id

        return wizard.finish_page_id

    def _on_executable_changed(self, text: str) -> None:
        text = text.strip()

        # Kézzel átírt indítófájlnál a "Megtaláltam" üzenet már nem igaz.
        if text != self._auto_executable:
            self._show_dos_status("", ok=True)

        if (
            self.kind() == "standalone"
            and not self._runner_manually_set
            and text.lower().endswith(".exe")
        ):
            self.runner_combo.setCurrentIndex(self.runner_combo.findData("wine"))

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

    # --- DOS-os játék: indítófájl név alapján ----------------------------

    def _dos_hint(self) -> str:
        dirs = dos_game_dirs(load_settings().get("dos_games_dir"))
        where = f" ({dirs[0]})" if dirs else ""
        return (
            f"Elég a nevet megadni: a launcher a DOS-játékok mappájában{where} megkeresi "
            "az indítófájlt. Vagy válaszd ki a játék mappáját a Mappa… gombbal."
        )

    def _show_dos_status(self, text: str, ok: bool) -> None:
        color = "#3fae6a" if ok else "#d08a2e"
        self.dos_status_label.setStyleSheet(f"color: {color};")
        self.dos_status_label.setText(text)
        self.dos_status_label.setVisible(bool(text))

    def _auto_find_dos_executable(self) -> None:
        """A név alapján kitölti az indítófájlt, ha még üres, vagy korábban is így töltődött ki."""

        # A név mező a varázsló bezárásakor (fókuszvesztéskor) is jelez: ekkor már nincs mit keresni.
        if not hasattr(self.wizard(), "type_page") or self.kind() != "dosbox":
            return

        current = self.executable_edit.text().strip()
        name = self.name_edit.text().strip()

        if (current and current != self._auto_executable) or not name:
            return

        found = find_dos_game(name, load_settings().get("dos_games_dir"))

        if found is None:
            if current:
                # Az előző név találata már nem érvényes.
                self.executable_edit.clear()
                self._auto_executable = ""

            self._show_dos_status(
                f"Nem találtam: „{name}” – válaszd ki a mappáját.",
                ok=False,
            )
            return

        folder, executable = found
        self._set_dos_executable(executable, f"✔ Megtaláltam: {folder.name}/{executable.name}")

    def _choose_dos_folder(self) -> None:
        settings = load_settings()
        dirs = dos_game_dirs(settings.get("dos_games_dir"))
        start = str(dirs[0]) if dirs else str(Path.home())

        folder = QFileDialog.getExistingDirectory(self, "A játék mappájának kiválasztása", start)

        if not folder:
            return

        folder_path = Path(folder)
        executable = find_dos_executable(folder_path, self.name_edit.text().strip())

        if executable is None:
            QMessageBox.warning(
                self,
                "Nincs indítófájl",
                f"A mappában nem találtam DOS-os programot (.exe, .com, .bat):\n\n{folder}",
            )
            return

        if not self.name_edit.text().strip():
            self.name_edit.setText(folder_path.name)

        # A gyűjtőmappát megjegyzi: a következő játékot a név alapján már itt keresi.
        settings["dos_games_dir"] = str(folder_path.parent)
        save_settings(settings)

        self._set_dos_executable(executable, f"✔ A mappában talált indítófájl: {executable.name}")

    def _set_dos_executable(self, executable: Path, message: str) -> None:
        self._auto_executable = str(executable)
        self.executable_edit.setText(str(executable))
        self._show_dos_status(message, ok=True)
        self.dos_status_label.setToolTip(
            f"{executable}\n\nHa nem ez indítja a játékot, válaszd ki a helyeset a Tallózás… gombbal."
        )

    # --- tallózás --------------------------------------------------------

    def _browse_executable(self) -> None:
        kind = self.kind()
        file_filter = "Minden fájl (*)"

        if kind == "cd":
            file_filter = "Lemezképek (*.iso);;Minden fájl (*)"
        elif kind == "installer":
            file_filter = "Telepítők és lemezképek (*.exe *.iso);;Minden fájl (*)"
        elif kind == "dosbox":
            file_filter = "DOS-os programok (*.exe *.EXE *.com *.COM *.bat *.BAT);;Minden fájl (*)"

        start_dir = str(Path.home())
        current = self.executable_edit.text().strip()

        if current and Path(current).parent.is_dir():
            start_dir = str(Path(current).parent)
        elif kind == "dosbox":
            dirs = dos_game_dirs(load_settings().get("dos_games_dir"))
            start_dir = str(dirs[0]) if dirs else start_dir

        file_path, _ = QFileDialog.getOpenFileName(
            self, "Fájl kiválasztása", start_dir, file_filter
        )

        if file_path:
            self.executable_edit.setText(file_path)

    def _browse_icon(self) -> None:
        dialog = IconBrowserDialog(
            self.icon_edit.text().strip() or None, self, game_name=self.name_edit.text().strip()
        )

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        chosen = dialog.selected_path()

        if chosen is not None:
            self.icon_edit.setText(chosen)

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

        # A névütközést már itt jelezzük, ne csak a varázsló végén (akkor minden kitöltött
        # adat elveszne).
        candidate = {"name": name}
        set_demo(candidate, self.demo_checkbox.isChecked())

        if any(same_identity(candidate, existing) for existing in load_games()):
            edition = "demóként" if self.demo_checkbox.isChecked() else "teljes verzióként"
            other = "teljes verzióként" if self.demo_checkbox.isChecked() else "demóként"
            return warn(
                "Már szerepel a listában",
                f"Ilyen nevű játék már szerepel a launcherben {edition}:\n\n{name}\n\n"
                "Ha újra akarod telepíteni, előbb töröld a meglévőt (a prefixével együtt), "
                f"vagy adj neki más nevet. Ugyanezzel a névvel {other} felveheted.",
            )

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

        if kind == "installer" and self.extra_discs():
            if not is_iso:
                return warn(
                    "További lemezek",
                    "További lemezek csak akkor adhatók meg, ha a telepítő is lemezkép (.iso).",
                )

            for disc in self.extra_discs():
                if not Path(disc).is_file():
                    return warn("Nem található lemez", f"A lemezkép nem található:\n\n{disc}")

                if disc == path:
                    return warn("Ismétlődő lemez", "Az 1. lemez nem szerepelhet a további lemezek között.")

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


class WineConfigPage(QWizardPage):
    """3. oldal (csak Wine-nál): az ajánlott Wine-profil, szerkeszthető beállításokkal."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setTitle("Wine-konfiguráció")

        self.recommendation_label = QLabel()
        self.recommendation_label.setWordWrap(True)

        self.profile_combo = QComboBox()

        for profile_id, label in profile_choices():
            self.profile_combo.addItem(label, profile_id)

        self._profile_manually_set = False
        self.profile_combo.activated.connect(self._profile_chosen)

        self.editor = WineSettingsEditor()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.editor)

        winecfg_note = QLabel(
            "A teljes Wine-beállítóablak (winecfg) a játék felvétele után a "
            "Tulajdonságokban nyitható meg."
        )
        winecfg_note.setWordWrap(True)

        top = QFormLayout()
        top.addRow("Profil:", self.profile_combo)

        layout = QVBoxLayout()
        layout.addWidget(self.recommendation_label)
        layout.addLayout(top)
        layout.addWidget(scroll, 1)
        layout.addWidget(winecfg_note)
        self.setLayout(layout)

    def initializePage(self) -> None:
        data_page = self.wizard().game_data_page

        # A teljes útvonal (a mappák neve is) számít: a telepítő gyakran csak "setup.exe",
        # a játék neve viszont a mappában van.
        suggested = suggest_profile(
            data_page.name_edit.text(), data_page.executable_edit.text().strip()
        )

        if suggested == DEFAULT_PROFILE_ID:
            self.recommendation_label.setText(
                "Ehhez a játékhoz nincs ajánlott profil. Az általános beállításokat "
                "töltöttem be, ezeket szabadon szerkesztheted, vagy válassz másik profilt."
            )
        else:
            label = dict(profile_choices())[suggested]
            self.recommendation_label.setText(f"Ajánlott profil: {label}. A beállítások szerkeszthetők.")

        if not self._profile_manually_set:
            self.profile_combo.setCurrentIndex(self.profile_combo.findData(suggested))

        self._load_profile()

    def _profile_chosen(self, _index) -> None:
        self._profile_manually_set = True
        self._load_profile()

    def _load_profile(self) -> None:
        self.editor.load(settings_for_profile(self.profile_combo.currentData()))

    def wine_settings(self) -> dict:
        return self.editor.settings()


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

        # A profil "install_note" szövege (pl. Worms 2: mit ne csinálj a telepítés közben).
        self.install_note_box = QGroupBox("Fontos a telepítés előtt")
        self.install_note_label = QLabel()
        self.install_note_label.setWordWrap(True)
        self.install_note_label.setTextFormat(Qt.TextFormat.RichText)
        note_layout = QVBoxLayout(self.install_note_box)
        note_layout.addWidget(self.install_note_label)
        self.install_note_box.hide()

        layout = QVBoxLayout()
        layout.addWidget(label)
        layout.addWidget(self.install_note_box)
        layout.addWidget(self.create_menu_icon_checkbox)
        layout.addWidget(self.create_desktop_icon_checkbox)
        layout.addStretch(1)
        self.setLayout(layout)

    def initializePage(self) -> None:
        wizard = self.wizard()
        note = ""

        if wizard is not None and wizard.kind() == "installer" and wizard.game_data_page.runner() == "wine":
            note = str(wizard.wine_page.wine_settings().get("install_note") or "").strip()

        self.install_note_label.setText(note)
        self.install_note_box.setVisible(bool(note))

        # A sortöréses (RichText) címke magasságát a layout magától alulbecsüli,
        # ezért a varázsló szélességéhez mért magasságot rögzítjük.
        if note:
            width = max(self.width(), 480) - 60
            self.install_note_label.setMinimumHeight(self.install_note_label.heightForWidth(width))


class AddGameWizard(QWizard):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.setWindowTitle("Új játék hozzáadása")

        self.type_page = TypePage()
        self.game_data_page = GameDataPage()
        self.wine_page = WineConfigPage()
        self.finish_page = FinishPage()

        self.addPage(self.type_page)
        self.addPage(self.game_data_page)
        self.wine_page_id = self.addPage(self.wine_page)
        self.finish_page_id = self.addPage(self.finish_page)

        self.setOption(QWizard.NoBackButtonOnStartPage, True)

        # Az első oldal fejléce egy sorral magasabb (üres sor a tipp és az elválasztó vonal közt).
        self.currentIdChanged.connect(lambda _id: QTimer.singleShot(0, self._fit_header))
        QTimer.singleShot(0, self._fit_header)

    def _fit_header(self) -> None:
        """
        A QWizard a fejlécet két alcímsor magasságára rögzíti; az első oldalon, ahol a tipp is
        a fejlécben van, egy sornyi hely kell még. A többi oldalon marad a Qt alapmagassága.
        """

        subtitle = next(
            (label for label in self.findChildren(QLabel) if label.text().startswith(self.type_page.subTitle()[:20])),
            None,
        )

        if subtitle is None:
            return

        header = subtitle.parentWidget()
        extra = subtitle.fontMetrics().lineSpacing()

        if not hasattr(self, "_header_base"):
            self._header_base = header.minimumHeight()

        height = self._header_base + (extra if self.currentPage() is self.type_page else 0)
        if height > self._header_base and not getattr(self, "_header_grown", False):
            # Az ablak egyszer ugyanennyit nő, hogy a lap tartalma ne szoruljon össze.
            self._header_grown = True
            self.resize(self.width(), self.height() + extra)

        header.setFixedHeight(height)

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
            "description": page.description_edit.toPlainText().strip(),
            "type": game_type,
            "desktop_path": "",
        }

        set_demo(game_data, page.demo_checkbox.isChecked())

        if game_type == "wine":
            game_data["wine_settings"] = self.wine_page.wine_settings()

        if kind == "installer":
            game_data["is_installer"] = True

            if path.lower().endswith(".iso"):
                # Az ISO útvonalát külön is eltároljuk, hogy a játék később
                # (lemezellenőrzéshez) újra felcsatolható legyen.
                game_data["iso_path"] = path
                extra = page.extra_discs()

                if extra:
                    game_data["iso_paths"] = [path, *extra]

        # Lemezről futó játék, amit telepítősként vettek fel (pl. DCCD002): a profil
        # tudja, hogy nincs mit telepíteni, és melyik a lemezen az indítófájl.
        if kind == "installer" and path.lower().endswith(".iso"):
            disc_exe = disc_executable_for_profile((game_data.get("wine_settings") or {}).get("profile"))

            if disc_exe:
                game_data.pop("is_installer", None)
                game_data.pop("iso_paths", None)
                kind = "cd"
                page.disc_exe_edit.setText(disc_exe)

        if kind == "cd":
            relative = page.disc_exe_edit.text().strip().lstrip("/")
            game_data["iso_path"] = path
            game_data["disc_executable"] = relative
            # A felcsatolási pont játékonként állandó, így az útvonal indításkor érvényes.
            game_data["executable_path"] = str(mount_point_for(game_slug(game_data)) / relative)

        return game_data

    def should_create_menu_icon(self):
        return self.finish_page.create_menu_icon_checkbox.isChecked()

    def should_create_desktop_icon(self):
        return self.finish_page.create_desktop_icon_checkbox.isChecked()

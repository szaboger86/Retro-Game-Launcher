from __future__ import annotations

import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

# (winecfg azonosító, felirat)
WINDOWS_VERSIONS = [
    ("win11", "Windows 11"),
    ("win10", "Windows 10"),
    ("win81", "Windows 8.1"),
    ("win7", "Windows 7"),
    ("vista", "Windows Vista"),
    ("winxp64", "Windows XP 64 bites"),
    ("winxp", "Windows XP"),
    ("win2k", "Windows 2000"),
    ("winme", "Windows ME"),
    ("win98", "Windows 98"),
    ("win95", "Windows 95"),
]

ARCHITECTURES = [
    ("", "Alapértelmezett"),
    ("win32", "32 bites (win32)"),
    ("win64", "64 bites (win64)"),
]

from apps.core.display_session import GAMESCOPE_WAYLAND_ONLY

# A "umu" kulcs értéke: None = automatikus, True = umu (Proton), False = Wine.
LAUNCHERS = [
    ("auto", "Automatikus (Wine; Proton-prefixnél umu)"),
    ("umu", "umu (Proton)"),
    ("wine", "Wine"),
]

RESOLUTIONS = ["auto", "640x400", "640x480", "800x600", "1024x768", "1280x720", "1280x960", "1920x1080"]


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


class WineSettingsEditor(QWidget):
    """
    Egy játék Wine-beállításainak szerkesztője (profil tartalma). Ugyanazt a
    szótárat olvassa és adja vissza, amit a Wine-profilok használnak, a nem
    szerkeszthető kulcsokat (pl. "files", "profile") megőrzi.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._base: dict = {}

        self.windows_combo = QComboBox()

        for value, label in WINDOWS_VERSIONS:
            self.windows_combo.addItem(label, value)

        self.launcher_combo = QComboBox()

        for value, label in LAUNCHERS:
            self.launcher_combo.addItem(label, value)

        self.launcher_combo.setToolTip(
            "Automatikus: az új játék Wine-nal fut; a már umu-val (Protonnal) létrehozott "
            "prefix umu-val fut tovább.\n"
            "umu (Proton): opcionális, főleg az újabb, Direct3D 9-es vagy későbbi játékokhoz "
            "(a DXVK-t és a játékonkénti javításokat a Proton hozza). Telepítés előtt érdemes "
            "beállítani, mert a prefixet ez hozza létre.\n"
            "A váltás a meglévő prefixet nem alakítja át: a Wine-os prefixet a Proton "
            "az első indításkor frissíti, visszafelé ez nem működik."
        )

        self.game_id_edit = QLineEdit()
        self.game_id_edit.setPlaceholderText("automatikus (a umu-adatbázisból)")
        self.game_id_edit.setToolTip(
            "A umu-adatbázis azonosítója (pl. umu-17300). Ez alapján alkalmazza a Proton a "
            "játék saját javításait (protonfixes). Üresen a launcher a név / indítófájl "
            "alapján keresi ki."
        )

        self.arch_combo = QComboBox()

        for value, label in ARCHITECTURES:
            self.arch_combo.addItem(label, value)

        arch_note = QLabel(
            "A prefix architektúrája csak a létrehozáskor számít (Wine-nal; a Proton-prefix "
            "mindig 64 bites)."
        )
        arch_note.setWordWrap(True)

        self.fullscreen_check = QCheckBox("Teljes képernyő (virtuális asztal nélkül)")
        self.gamescope_check = QCheckBox("Skálázás gamescope-pal (Wayland, kis felbontású játékhoz)")
        self.gamescope_wayland_check = QCheckBox("    csak Wayland-munkamenetben (X11-en a Wine maga vált felbontást)")
        self.gamescope_check.toggled.connect(self.gamescope_wayland_check.setEnabled)
        self.cnc_ddraw_check = QCheckBox("Skálázás cnc-ddraw-val (régi 2D-s DirectDraw-játékhoz)")
        self.kwin_check = QCheckBox("Teljes képernyő kényszerítése KDE-ablakszabállyal")
        self.kwin_check.setToolTip(
            "KDE Waylanden a játék ablaka magától nem mindig kerül teljes képernyőre. "
            "Indításkor a launcher felajánlja egy ablakszabály létrehozását."
        )
        self.frame_check = QCheckBox("Ablakkeret kényszerítése (KDE, virtuális asztalnál)")
        self.frame_check.setToolTip(
            "Ha a játék ablakának nincs kerete és nem mozgatható. Indításkor a launcher "
            "felajánlja egy KDE-ablakszabály létrehozását, ami minden virtuális asztalos játékra érvényes."
        )
        self.cnc_ddraw_check.setToolTip(
            "A játék mappájába kerülő ddraw.dll a képet a teljes képernyőre nagyítja, "
            "a beállított felbontástól függetlenül. Első indításkor letölti (kb. 3 MB)."
        )

        self.resolution_combo = QComboBox()
        self.resolution_combo.setEditable(True)
        self.resolution_combo.addItems(RESOLUTIONS)
        self.resolution_combo.setFixedWidth(140)

        self.resolution_help_button = QToolButton()
        self.resolution_help_button.setText("?")
        self.resolution_help_button.setToolTip("Mikor számít a felbontás?")
        self.resolution_help_button.clicked.connect(self._show_resolution_help)

        self.sync_check = QCheckBox("Esync és Fsync kikapcsolása")
        self.prime_check = QCheckBox("NVIDIA GPU használata (PRIME offload)")

        self.winetricks_edit = QPlainTextEdit()
        self.winetricks_edit.setPlaceholderText("pl. d3dx9 vcrun2010 dinput8 (szóközzel elválasztva)")
        self.winetricks_edit.setFixedHeight(60)

        self.registry_edit = QPlainTextEdit()
        self.registry_edit.setPlaceholderText(
            r"Soronként: kulcs | név | érték | típus" "\n"
            r"pl. HKCU\Software\Wine\Direct3D | DirectDrawRenderer | opengl | REG_SZ"
        )
        self.registry_edit.setFixedHeight(60)

        self.env_edit = QPlainTextEdit()
        self.env_edit.setPlaceholderText("Soronként: NÉV=érték, pl. SDL_VIDEODRIVER=x11")
        self.env_edit.setFixedHeight(48)

        self.keep_edit = QPlainTextEdit()
        self.keep_edit.setPlaceholderText(
            "Soronként egy fájl vagy mappa. A Program Files-szal kezdődő útvonal a C: meghajtóhoz\n"
            "képest értendő (pl. Program Files (x86)/Crytek/Crysis/Game/Config/diff_easy.cfg),\n"
            "minden más a felhasználói mappához képest (pl. Documents/My Games/Crysis/game.cfg)."
        )
        self.keep_edit.setFixedHeight(64)

        basics = QGroupBox("Alap")
        basics_form = QFormLayout(basics)
        basics_form.addRow("Futtató:", self.launcher_combo)
        basics_form.addRow("umu GAMEID:", self.game_id_edit)
        basics_form.addRow("Windows-verzió:", self.windows_combo)
        basics_form.addRow("Prefix:", self.arch_combo)
        basics_form.addRow("", arch_note)

        display = QGroupBox("Megjelenítés")
        display_layout = QVBoxLayout(display)
        display_layout.addWidget(self.fullscreen_check)
        display_layout.addWidget(self.gamescope_check)
        display_layout.addWidget(self.gamescope_wayland_check)
        display_layout.addWidget(self.cnc_ddraw_check)
        display_layout.addWidget(self.kwin_check)
        display_layout.addWidget(self.frame_check)
        resolution_form = QFormLayout()
        resolution_row = QHBoxLayout()
        resolution_row.addWidget(self.resolution_combo)
        resolution_row.addWidget(self.resolution_help_button)
        resolution_row.addStretch(1)
        resolution_form.addRow("Játék felbontása:", resolution_row)
        display_layout.addLayout(resolution_form)
        display_layout.addWidget(self.prime_check)

        advanced = QGroupBox("Haladó")
        advanced_layout = QVBoxLayout(advanced)
        advanced_layout.addWidget(self.sync_check)
        advanced_layout.addWidget(QLabel("Winetricks-komponensek:"))
        advanced_layout.addWidget(self.winetricks_edit)
        advanced_layout.addWidget(QLabel("Registry-bejegyzések:"))
        advanced_layout.addWidget(self.registry_edit)
        advanced_layout.addWidget(QLabel("Környezeti változók:"))
        advanced_layout.addWidget(self.env_edit)
        keep_header = QHBoxLayout()
        keep_header.addWidget(
            QLabel("Megőrzendő fájlok (a Játéklista mentésébe kerülnek, újratelepítés után visszakerülnek):")
        )

        keep_info = QLabel("ⓘ")
        keep_info.setCursor(Qt.CursorShape.WhatsThisCursor)
        keep_info.setToolTip(
            "A C:\\ meghajtó (a Wine-prefix drive_c mappája) alapértelmezett, ezt nem kell megadni.\n"
            "A Program Files-szal kezdődő útvonal automatikusan a C: meghajtóhoz tartozik:\n"
            "  Program Files (x86)/Crytek/Crysis/Game/Config/diff_easy.cfg\n"
            "Minden más útvonal a felhasználói mappához képest értendő:\n"
            "  Documents/My Games/Crysis/game.cfg\n"
            "A mappanevekben a kis- és nagybetű számít."
        )
        keep_header.addWidget(keep_info)
        keep_header.addStretch(1)

        advanced_layout.addLayout(keep_header)
        advanced_layout.addWidget(self.keep_edit)

        # Diszkrét figyelmeztetés: a profil értékei a tesztelt, működő receptet adják.
        # A színek rögzítettek, hogy sötét témán is olvasható legyen a sárga háttéren.
        hint = QLabel(
            "💡 <b>Tipp:</b> a játék alapbeállításait (pl. gamescope, cnc-ddraw és a hozzájuk "
            "tartozó többi érték) érdemes az <b>ajánlott alapértéken hagyni</b>. "
            "Ezek játékonként tesztelt receptek; egy rossz kombináció (pl. gamescope + "
            "cnc-ddraw) akár le is fagyaszthatja a játékot."
        )
        hint.setWordWrap(True)
        hint.setTextFormat(Qt.TextFormat.RichText)
        hint.setStyleSheet(
            "background: #fff3bf; color: #4a3b00; border: 1px solid #e0c25a;"
            " border-radius: 4px; padding: 8px;"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.prefix_name_label = QLabel()
        self.prefix_name_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.prefix_name_label.hide()

        layout.addWidget(hint)
        layout.addWidget(self.prefix_name_label)
        layout.addWidget(basics)
        layout.addWidget(display)
        layout.addWidget(advanced)
        layout.addStretch()

    # --- betöltés / kiolvasás ---------------------------------------------

    def _show_resolution_help(self) -> None:
        QMessageBox.information(
            self,
            "Játék felbontása",
            "A felbontás-mező csak akkor számít, ha van, ami felhasználja:\n\n"
            "• virtuális asztal (a „Teljes képernyő” nincs bepipálva): ekkora lesz "
            "a játék ablaka;\n"
            "• gamescope (teljes képernyő mellett): a játék ekkora képernyőt lát, és "
            "a gamescope ezt nagyítja a kijelzőre.\n\n"
            "Teljes képernyőn, gamescope nélkül a mező hatástalan: a felbontást a játék "
            "saját beállításai (vagy pl. a cnc-ddraw) döntik el.",
        )

    def load(self, settings: dict) -> None:
        self._base = copy.deepcopy(settings)

        index = self.windows_combo.findData(settings.get("windows_version", "win7"))

        if index == -1:
            version = str(settings.get("windows_version", ""))
            self.windows_combo.addItem(version, version)
            index = self.windows_combo.count() - 1

        self.windows_combo.setCurrentIndex(index)

        choice = settings.get("umu")
        launcher = "auto" if choice is None else ("umu" if choice else "wine")
        self.launcher_combo.setCurrentIndex(max(0, self.launcher_combo.findData(launcher)))
        self.game_id_edit.setText(str(settings.get("umu_game_id") or ""))

        self.arch_combo.setCurrentIndex(max(0, self.arch_combo.findData(settings.get("arch", ""))))

        self.fullscreen_check.setChecked(bool(settings.get("fullscreen")))
        self.gamescope_check.setChecked(bool(settings.get("gamescope")))
        self.gamescope_wayland_check.setChecked(settings.get("gamescope") == GAMESCOPE_WAYLAND_ONLY)
        self.gamescope_wayland_check.setEnabled(self.gamescope_check.isChecked())
        self.cnc_ddraw_check.setChecked(bool(settings.get("cnc_ddraw")))
        self.kwin_check.setChecked(bool(settings.get("kwin_fullscreen")))
        self.frame_check.setChecked(bool(settings.get("kwin_frame")))
        self.resolution_combo.setCurrentText(str(settings.get("resolution", "1024x768")))
        self.sync_check.setChecked(bool(settings.get("disable_sync")))
        self.prime_check.setChecked(bool(settings.get("prime_offload")))

        self.winetricks_edit.setPlainText(" ".join(settings.get("winetricks") or []))

        self.registry_edit.setPlainText(
            "\n".join(
                f"{entry.get('key', '')} | {entry.get('name', '')} | "
                f"{entry.get('value', '')} | {entry.get('type', 'REG_SZ')}"
                for entry in settings.get("registry") or []
            )
        )

        self.env_edit.setPlainText(
            "\n".join(f"{key}={value}" for key, value in (settings.get("env") or {}).items())
        )

        self.keep_edit.setPlainText("\n".join(self._keep_paths_default()))

    def show_game_info(self, game: dict) -> None:
        """A játék tényleges futtatója és az automatikusan talált GAMEID (tájékoztatás)."""

        from apps.core import umu
        from apps.core.wine_settings import uses_umu, wine_prefix_path

        self.prefix_name_label.setText(f"Wine-prefix: <b>{wine_prefix_path(game).name}</b>")
        self.prefix_name_label.show()

        found = umu.lookup_game_id(str(game.get("name", "")), game.get("executable_path"))
        self.game_id_edit.setPlaceholderText(f"automatikus: {found}")

        current = "umu (Proton)" if uses_umu(game) else "Wine"
        self.launcher_combo.setToolTip(
            f"Most ezzel fut: {current}.\n\n" + self.launcher_combo.toolTip()
        )

    def _keep_paths_default(self) -> list:
        settings = self._base

        if settings.get("keep_paths") is not None:
            return list(settings["keep_paths"])

        if settings.get("profile"):
            from apps.core.wine_profiles import settings_for_profile

            return list(settings_for_profile(settings["profile"]).get("keep_paths") or [])

        return []

    def settings(self) -> dict:
        result = copy.deepcopy(self._base)

        result["windows_version"] = self.windows_combo.currentData()

        launcher = self.launcher_combo.currentData()

        if launcher == "auto":
            result.pop("umu", None)
        else:
            result["umu"] = launcher == "umu"

        game_id = self.game_id_edit.text().strip()

        if game_id:
            result["umu_game_id"] = game_id
        else:
            result.pop("umu_game_id", None)
        result["fullscreen"] = self.fullscreen_check.isChecked()
        if not self.gamescope_check.isChecked():
            result["gamescope"] = False
        elif self.gamescope_wayland_check.isChecked():
            result["gamescope"] = GAMESCOPE_WAYLAND_ONLY
        else:
            result["gamescope"] = True

        result["kwin_fullscreen"] = self.kwin_check.isChecked()

        result["kwin_frame"] = self.frame_check.isChecked()

        if result["kwin_frame"] and not self._base.get("kwin_frame"):
            result.pop("kwin_frame_declined", None)

        # Bekapcsoláskor a korábbi "ne kérdezd" válasz törlődik, hogy újra rákérdezzen.
        if result["kwin_fullscreen"] and not self._base.get("kwin_fullscreen"):
            result.pop("kwin_rule_declined", None)

        # A profil szótáras (egyedi ddraw.ini-értékes) beállítása bekapcsolva megmarad.
        if not self.cnc_ddraw_check.isChecked():
            result["cnc_ddraw"] = False
        elif not result.get("cnc_ddraw"):
            result["cnc_ddraw"] = True
        result["disable_sync"] = self.sync_check.isChecked()
        result["prime_offload"] = self.prime_check.isChecked()

        arch = self.arch_combo.currentData()

        if arch:
            result["arch"] = arch
        else:
            result.pop("arch", None)

        resolution = self.resolution_combo.currentText().strip().lower().replace(" ", "")
        width, _, height = resolution.partition("x")

        if resolution == "auto" or (width.isdigit() and height.isdigit()):
            result["resolution"] = resolution

        result["winetricks"] = self.winetricks_edit.toPlainText().split()

        registry = []

        for line in _lines(self.registry_edit.toPlainText()):
            parts = [part.strip() for part in line.split("|")]

            if len(parts) >= 3 and parts[0] and parts[1]:
                registry.append({
                    "key": parts[0],
                    "name": parts[1],
                    "value": parts[2],
                    "type": parts[3] if len(parts) > 3 and parts[3] else "REG_SZ",
                })

        result["registry"] = registry

        env = {}

        for line in _lines(self.env_edit.toPlainText()):
            key, separator, value = line.partition("=")

            if separator and key.strip():
                env[key.strip()] = value.strip()

        result["env"] = env

        result["keep_paths"] = _lines(self.keep_edit.toPlainText())

        # Üres listákat nem tárolunk, hogy a profil átlátható maradjon.
        for key in ("winetricks", "registry", "env"):
            if not result[key]:
                result.pop(key)

        # A keep_paths üresen is érvényes érték (kikapcsolja a profil alapértékét), ezért marad.

        return result

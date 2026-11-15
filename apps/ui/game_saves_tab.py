"""
Retro Game Launcher - a Tulajdonságok ablak „Mentések” füle

Megmutatja a játékmentések és a játék beállításainak helyét és méretét, és
biztonsági mentést készít / tölt vissza egy választott mappából (pl. külső
meghajtó). A logika az apps/core/game_saves.py-ban van, itt csak a felület.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from apps.core import game_saves
from apps.core.app_settings import load_settings, save_settings
from apps.ui.main_window_parts.game_helpers import format_size


BACKUP_DIR_SETTING = "save_backup_dir"

# (felirat, fajták) a „Mit” választóhoz
KIND_CHOICES = [
    ("Mentések és beállítások", ["saves", "config"]),
    ("Csak a mentések", ["saves"]),
    ("Csak a beállítások", ["config"]),
]


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _selectable_label() -> QLabel:
    label = QLabel()
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setWordWrap(True)
    return label


class GameSavesTab(QWidget):
    """
    `game_provider` a játék pillanatnyi adatait adja (a Tulajdonságok ablak még nem
    mentett módosításaival, pl. az indítófájllal).
    """

    def __init__(self, game_provider: Callable[[], dict], parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._game_provider = game_provider
        game = game_provider()
        self._profile_specs = game_saves.profile_location_specs(game)
        specs = game_saves.location_specs(game)

        # --- adatok
        self.unknown_label = QLabel(
            "Ehhez a játékhoz nincs ismert mentéshely. Add meg kézzel lent "
            "(a Tulajdonságok mentésekor a játék bejegyzésébe kerül)."
        )
        self.unknown_label.setWordWrap(True)

        self.saves_size_label = QLabel()
        self.saves_path_label = _selectable_label()
        self.config_size_label = QLabel()
        self.config_path_label = _selectable_label()

        self.open_saves_button = QPushButton("Mentések mappájának megnyitása")
        self.open_saves_button.clicked.connect(self._open_saves_folder)

        # --- kézi megadás
        self.saves_edit = QPlainTextEdit("\n".join(specs["saves"]))
        self.config_edit = QPlainTextEdit("\n".join(specs["config"]))

        for edit in (self.saves_edit, self.config_edit):
            edit.setPlaceholderText(
                "Soronként egy mappa vagy fájl. Wine-nál a prefix felhasználói mappájához "
                "viszonyítva (pl. Documents/My Games/Játék/SaveGames), vagy abszolút útvonal."
            )
            edit.setFixedHeight(64)
            edit.textChanged.connect(self._schedule_refresh)

        self.add_saves_button = QPushButton("Mappa hozzáadása...")
        self.add_saves_button.clicked.connect(lambda: self._add_folder(self.saves_edit))
        self.add_config_button = QPushButton("Mappa hozzáadása...")
        self.add_config_button.clicked.connect(lambda: self._add_folder(self.config_edit))

        self.defaults_button = QPushButton("Profil alapértékei")
        self.defaults_button.setToolTip("Visszaállítja a Wine-profilban ismert helyeket")
        self.defaults_button.setEnabled(any(self._profile_specs.values()))
        self.defaults_button.clicked.connect(self._reset_to_profile)

        self.refresh_button = QPushButton("Frissítés")
        self.refresh_button.clicked.connect(self.refresh)

        # --- biztonsági mentés
        self.kind_combo = QComboBox()

        for label, kinds in KIND_CHOICES:
            self.kind_combo.addItem(label, kinds)

        self.backup_dir_edit = QLineEdit(str(load_settings().get(BACKUP_DIR_SETTING) or ""))
        self.backup_dir_edit.setPlaceholderText("pl. a külső meghajtó egy mappája")
        self.backup_dir_edit.editingFinished.connect(self._backup_dir_changed)

        self.backup_dir_button = QPushButton("Tallózás...")
        self.backup_dir_button.clicked.connect(self._choose_backup_dir)

        self.backup_button = QPushButton("Biztonsági mentés most")
        self.backup_button.clicked.connect(self._create_backup)

        self.backups_combo = QComboBox()
        self.backups_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)

        self.browse_backup_button = QPushButton("Másik mentés...")
        self.browse_backup_button.setToolTip("Egy mentés mappájának kiválasztása (benne backup.json)")
        self.browse_backup_button.clicked.connect(self._browse_backup)

        self.restore_button = QPushButton("Betöltés")
        self.restore_button.clicked.connect(self._restore_backup)

        self.open_backup_button = QPushButton("Mappa megnyitása")
        self.open_backup_button.clicked.connect(self._open_selected_backup)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(400)
        self._refresh_timer.timeout.connect(self.refresh)

        self._build_ui()
        self.refresh()
        self._reload_backups()

    # --- felépítés ---------------------------------------------------------

    def _build_ui(self) -> None:
        info_box = QGroupBox("Játékmentések és beállítások")
        info_form = QFormLayout(info_box)
        info_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        info_form.addRow(self.unknown_label)
        info_form.addRow("Pillanatnyi játékmentés mérete:", self.saves_size_label)
        info_form.addRow("Játék mentéseinek helye:", self.saves_path_label)
        info_form.addRow("Beállítások mérete:", self.config_size_label)
        info_form.addRow("Játék beállításainak helye:", self.config_path_label)
        info_form.addRow("", self.open_saves_button)

        places_box = QGroupBox("Helyek megadása")
        places_form = QFormLayout(places_box)

        saves_row = QHBoxLayout()
        saves_row.addWidget(self.saves_edit, 1)
        saves_row.addWidget(self.add_saves_button, alignment=Qt.AlignmentFlag.AlignTop)
        places_form.addRow("Mentések:", saves_row)

        config_row = QHBoxLayout()
        config_row.addWidget(self.config_edit, 1)
        config_row.addWidget(self.add_config_button, alignment=Qt.AlignmentFlag.AlignTop)
        places_form.addRow("Beállítások:", config_row)

        places_buttons = QHBoxLayout()
        places_buttons.addWidget(self.defaults_button)
        places_buttons.addWidget(self.refresh_button)
        places_buttons.addStretch(1)
        places_form.addRow("", places_buttons)

        backup_box = QGroupBox("Biztonsági mentés és betöltés")
        backup_form = QFormLayout(backup_box)
        backup_form.addRow("Mit:", self.kind_combo)

        dir_row = QHBoxLayout()
        dir_row.addWidget(self.backup_dir_edit, 1)
        dir_row.addWidget(self.backup_dir_button)
        backup_form.addRow("Mentési hely:", dir_row)
        backup_form.addRow("", self.backup_button)

        backups_row = QHBoxLayout()
        backups_row.addWidget(self.backups_combo, 1)
        backups_row.addWidget(self.browse_backup_button)
        backup_form.addRow("Korábbi mentés:", backups_row)

        restore_row = QHBoxLayout()
        restore_row.addWidget(self.restore_button)
        restore_row.addWidget(self.open_backup_button)
        restore_row.addStretch(1)
        backup_form.addRow("", restore_row)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.addWidget(info_box)
        layout.addWidget(backup_box)
        layout.addWidget(places_box)
        layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(content)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(scroll)

    # --- adatok ------------------------------------------------------------

    def _edited_specs(self) -> dict[str, list[str]]:
        return {
            "saves": _lines(self.saves_edit.toPlainText()),
            "config": _lines(self.config_edit.toPlainText()),
        }

    def current_game(self) -> dict:
        """A játék a fülön megadott helyekkel."""

        return dict(self._game_provider(), **{game_saves.GAME_KEY: self._edited_specs()})

    def apply_to(self, game: dict) -> None:
        """A Tulajdonságok mentésekor: a kézi helyek a játék bejegyzésébe (ha eltérnek)."""

        specs = self._edited_specs()

        # A profillal egyező helyeket nem tároljuk, így a profil későbbi javítása érvényesül.
        if specs == self._profile_specs:
            game.pop(game_saves.GAME_KEY, None)
        else:
            game[game_saves.GAME_KEY] = specs

    def _schedule_refresh(self) -> None:
        self._refresh_timer.start()

    def refresh(self) -> None:
        game = self.current_game()
        paths = game_saves.locations(game)

        self.unknown_label.setVisible(not any(paths.values()))

        for kind, size_label, path_label in (
            ("saves", self.saves_size_label, self.saves_path_label),
            ("config", self.config_size_label, self.config_path_label),
        ):
            kind_paths = paths.get(kind, [])

            if not kind_paths:
                size_label.setText("–")
                path_label.setText("nincs megadva")
                continue

            size, count = game_saves.size_of(kind_paths)
            size_label.setText(f"{format_size(size)} ({count} fájl)")
            path_label.setText("\n".join(self._describe_path(path) for path in kind_paths))

        self.open_saves_button.setEnabled(any(path.exists() for path in paths.get("saves", [])))

    @staticmethod
    def _describe_path(path: Path) -> str:
        if not path.exists():
            return f"{path}  (még nem létezik)"

        # A Wine a prefix Documents mappáját a valódi Dokumentumok mappára köti.
        real = path.resolve()
        return f"{path}\n   (valójában: {real})" if real != path else str(path)

    # --- helyek ------------------------------------------------------------

    def _add_folder(self, edit: QPlainTextEdit) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Mappa kiválasztása", str(Path.home()))

        if folder:
            lines = _lines(edit.toPlainText()) + [folder]
            edit.setPlainText("\n".join(lines))

    def _reset_to_profile(self) -> None:
        self.saves_edit.setPlainText("\n".join(self._profile_specs["saves"]))
        self.config_edit.setPlainText("\n".join(self._profile_specs["config"]))

    def _open_saves_folder(self) -> None:
        for path in game_saves.locations(self.current_game()).get("saves", []):
            if path.exists():
                folder = path if path.is_dir() else path.parent
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
                return

    # --- biztonsági mentés -------------------------------------------------

    def _selected_kinds(self) -> list[str]:
        return list(self.kind_combo.currentData() or [])

    def _backup_root(self) -> Path | None:
        text = self.backup_dir_edit.text().strip()
        return Path(text).expanduser() if text else None

    def _backup_dir_changed(self) -> None:
        settings = load_settings()
        value = self.backup_dir_edit.text().strip()

        if settings.get(BACKUP_DIR_SETTING, "") != value:
            settings[BACKUP_DIR_SETTING] = value
            save_settings(settings)

        self._reload_backups()

    def _choose_backup_dir(self) -> bool:
        root = self._backup_root()
        start = str(root) if root and root.is_dir() else str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "Biztonsági mentések helye", start)

        if not folder:
            return False

        self.backup_dir_edit.setText(folder)
        self._backup_dir_changed()
        return True

    def _create_backup(self) -> None:
        if self._backup_root() is None and not self._choose_backup_dir():
            return

        try:
            folder = game_saves.create_backup(
                self.current_game(), self._backup_root(), self._selected_kinds()
            )
        except (game_saves.SaveError, OSError) as error:
            QMessageBox.warning(self, "Biztonsági mentés", f"A mentés nem sikerült:\n\n{error}")
            return

        self._reload_backups(select=folder)
        QMessageBox.information(self, "Biztonsági mentés", f"Kész, a mentés helye:\n\n{folder}")

    def _reload_backups(self, select: Path | None = None) -> None:
        game = self.current_game()
        root = self._backup_root()
        backups = game_saves.list_backups(game, root) if root else []
        backups += game_saves.list_backups(game, game_saves.ASIDE_DIR)
        self._fill_backups(backups, select)

    def _fill_backups(self, backups: list, select: Path | None = None) -> None:
        self.backups_combo.clear()

        for info in backups:
            self.backups_combo.addItem(info.label(), str(info.folder))
            self.backups_combo.setItemData(
                self.backups_combo.count() - 1, str(info.folder), Qt.ItemDataRole.ToolTipRole
            )

        if not backups:
            self.backups_combo.addItem("nincs korábbi mentés", None)

        if select is not None:
            index = self.backups_combo.findData(str(select))
            self.backups_combo.setCurrentIndex(max(index, 0))

        has_backup = self.backups_combo.currentData() is not None
        self.restore_button.setEnabled(has_backup)
        self.open_backup_button.setEnabled(has_backup)

    def _browse_backup(self) -> None:
        root = self._backup_root()
        start = str(root) if root and root.is_dir() else str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "Mentés mappája (benne backup.json)", start)

        if not folder:
            return

        info = game_saves.read_backup(Path(folder))

        if info is None:
            QMessageBox.warning(
                self, "Mentés betöltése", "A mappában nincs a Retro Game Launcherrel készült mentés."
            )
            return

        index = self.backups_combo.findData(folder)

        if index < 0:
            if self.backups_combo.currentData() is None:
                self.backups_combo.clear()

            self.backups_combo.insertItem(0, info.label(), folder)
            index = 0

        self.backups_combo.setCurrentIndex(index)
        self.restore_button.setEnabled(True)
        self.open_backup_button.setEnabled(True)

    def _open_selected_backup(self) -> None:
        folder = self.backups_combo.currentData()

        if folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _restore_backup(self) -> None:
        folder = self.backups_combo.currentData()

        if not folder:
            return

        game = self.current_game()
        kinds = self._selected_kinds()

        try:
            plan = game_saves.plan_restore(game, Path(folder), kinds)
        except game_saves.SaveError as error:
            QMessageBox.warning(self, "Mentés betöltése", str(error))
            return

        if not plan.items:
            QMessageBox.information(
                self,
                "Mentés betöltése",
                "A kiválasztott mentésben nincs a játék jelenlegi helyeihez illő tétel "
                "(lehet, hogy más fajtát tartalmaz, lásd a „Mit” választót).",
            )
            return

        targets = "\n".join(str(item.target) for item in plan.items)
        existing = plan.existing()

        if existing:
            question = (
                "A játék helyén már vannak mentések / beállítások. Ezeket a betöltés előtt "
                f"félreteszem ide (innen később visszatölthetők):\n{game_saves.ASIDE_DIR}\n\n"
                f"Felülírt helyek:\n" + "\n".join(str(item.target) for item in existing)
                + "\n\nBetöltöd a mentést?"
            )
        else:
            question = f"Betöltöd a mentést ide?\n\n{targets}"

        answer = QMessageBox.question(
            self,
            "Mentés betöltése",
            question,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            count, aside, skipped = game_saves.restore_backup(game, Path(folder), kinds)
        except (game_saves.SaveError, OSError) as error:
            QMessageBox.warning(self, "Mentés betöltése", f"A betöltés nem sikerült:\n\n{error}")
            return

        message = f"Kész: {count} tétel betöltve."

        if aside is not None:
            message += f"\n\nA korábbi fájlok félretéve:\n{aside}"

        if skipped:
            message += "\n\nKihagyva (nincs megfelelő hely): " + ", ".join(skipped)

        self.refresh()
        self._reload_backups(select=Path(folder))
        QMessageBox.information(self, "Mentés betöltése", message)

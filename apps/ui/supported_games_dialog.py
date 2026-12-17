from __future__ import annotations

from html import escape

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from apps.core.logger import get_logger
from apps.core.supported_games import (
    RUNNERS,
    SupportedCategory,
    SupportedGame,
    load_categories,
    reset_to_defaults,
    save_categories,
)
from apps.core.wine_profiles import PROFILES


logger = get_logger(__name__)

# A fa elemein: (kategória indexe, játék indexe vagy None, ha maga a kategória)
POSITION_ROLE = Qt.ItemDataRole.UserRole


def _settings_to_text(settings: list[tuple[str, str]]) -> str:
    return "\n".join(f"{key}: {value}" for key, value in settings)


def _text_to_settings(text: str) -> list[tuple[str, str]]:
    """Soronként "Beállítás: érték"; kettőspont nélküli sor értéke üres."""

    settings = []

    for line in text.splitlines():
        if not line.strip():
            continue

        key, separator, value = line.partition(":")
        settings.append((key.strip(), value.strip()) if separator else (line.strip(), ""))

    return settings


class SupportedGameEditDialog(QDialog):
    """Egy támogatott játék felvétele / szerkesztése."""

    def __init__(
        self,
        categories: list[SupportedCategory],
        game: SupportedGame | None = None,
        category_title: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.setWindowTitle("Játék szerkesztése" if game else "Új támogatott játék")
        self.resize(560, 520)

        self.name_edit = QLineEdit(game.name if game else "")
        self.year_edit = QLineEdit(game.year if game else "")
        self.year_edit.setPlaceholderText("pl. 1996")

        # Szerkeszthető: új kategórianév beírásával új kategória jön létre.
        self.category_combo = QComboBox()
        self.category_combo.setEditable(True)
        self.category_combo.addItems([category.title for category in categories])

        if category_title:
            self.category_combo.setCurrentText(category_title)

        self.runner_combo = QComboBox()
        self.runner_combo.addItems(RUNNERS)

        if game:
            self.runner_combo.setCurrentText(game.runner)

        self.profile_combo = QComboBox()
        self.profile_combo.addItem("– nincs –", None)

        for profile_id, profile in PROFILES.items():
            self.profile_combo.addItem(profile["label"], profile_id)

        if game and game.profile:
            index = self.profile_combo.findData(game.profile)
            self.profile_combo.setCurrentIndex(max(index, 0))

        self.settings_edit = QPlainTextEdit(_settings_to_text(game.settings) if game else "")
        self.settings_edit.setPlaceholderText(
            "Soronként egy beállítás, pl.\nWindows-verzió: Windows 95\nFelbontás: 640x400"
        )

        self.notes_edit = QPlainTextEdit("\n".join(game.notes) if game else "")
        self.notes_edit.setPlaceholderText("Soronként egy megjegyzés (buktatók, tippek)")

        form = QFormLayout()
        form.addRow("Név:", self.name_edit)
        form.addRow("Megjelenés éve:", self.year_edit)
        form.addRow("Kategória:", self.category_combo)
        form.addRow("Futtató:", self.runner_combo)
        form.addRow("Profil:", self.profile_combo)
        form.addRow("Beállítások:", self.settings_edit)
        form.addRow("Megjegyzések:", self.notes_edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Mentés")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Mégse")
        buttons.accepted.connect(self._accept_if_valid)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _accept_if_valid(self) -> None:
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Hiányzó név", "Add meg a játék nevét.")
            return

        if not self.category_combo.currentText().strip():
            QMessageBox.warning(self, "Hiányzó kategória", "Válassz vagy írj be egy kategóriát.")
            return

        self.accept()

    def category_title(self) -> str:
        return self.category_combo.currentText().strip()

    def result_game(self) -> SupportedGame:
        return SupportedGame(
            name=self.name_edit.text().strip(),
            year=self.year_edit.text().strip(),
            runner=self.runner_combo.currentText(),
            profile=self.profile_combo.currentData(),
            settings=_text_to_settings(self.settings_edit.toPlainText()),
            notes=[
                line.strip()
                for line in self.notes_edit.toPlainText().splitlines()
                if line.strip()
            ],
        )


class SupportedCategoryEditDialog(QDialog):
    """Egy kategória (rendszer) nevének és leírásának szerkesztése."""

    def __init__(self, category: SupportedCategory | None = None, parent: QWidget | None = None):
        super().__init__(parent)

        self.setWindowTitle("Kategória szerkesztése" if category else "Új kategória")
        self.resize(480, 260)

        self.title_edit = QLineEdit(category.title if category else "")
        self.title_edit.setPlaceholderText("pl. Windows 98 – 32 bit (Wine)")
        self.description_edit = QPlainTextEdit(category.description if category else "")
        self.description_edit.setPlaceholderText("Milyen játékok tartoznak ide, mire kell figyelni")

        form = QFormLayout()
        form.addRow("Név:", self.title_edit)
        form.addRow("Leírás:", self.description_edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Mentés")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Mégse")
        buttons.accepted.connect(self._accept_if_valid)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _accept_if_valid(self) -> None:
        if not self.title_edit.text().strip():
            QMessageBox.warning(self, "Hiányzó név", "Add meg a kategória nevét.")
            return

        self.accept()

    def title(self) -> str:
        return self.title_edit.text().strip()

    def description(self) -> str:
        return self.description_edit.toPlainText().strip()


class SupportedGamesDialog(QDialog):
    """
    Súgó > Támogatott játékok: az eddig sikeresen kipróbált játékok, rendszer szerinti
    kategóriákban (DOS, Windows 95, Windows 10, Windows XP 64 bit), a működő beállításokkal.
    A lista szerkeszthető; a változások azonnal mentődnek az adatmappába.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setWindowTitle("Támogatott játékok")
        self.resize(940, 580)

        self.categories = load_categories()

        intro = QLabel(
            "Az eddig sikeresen kipróbált játékok. A kategória mutatja, milyen rendszeren "
            "futnak, így új játék felvételekor nem kell találgatni a Windows-verziót. "
            "A lista szerkeszthető, a változások azonnal mentődnek."
        )
        intro.setWordWrap(True)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Játék", "Futtató"])
        self.tree.setRootIsDecorated(True)
        self.tree.setMinimumWidth(320)
        self.tree.currentItemChanged.connect(self._on_current_changed)
        self.tree.itemDoubleClicked.connect(lambda _item, _column: self._edit_selected())

        self.details = QTextBrowser()
        self.details.setOpenExternalLinks(False)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.tree)
        splitter.addWidget(self.details)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)

        new_game_button = QPushButton("Új játék...")
        new_game_button.clicked.connect(self._new_game)
        new_category_button = QPushButton("Új kategória...")
        new_category_button.clicked.connect(self._new_category)
        self.edit_button = QPushButton("Szerkesztés...")
        self.edit_button.clicked.connect(self._edit_selected)
        self.delete_button = QPushButton("Törlés...")
        self.delete_button.clicked.connect(self._delete_selected)
        reset_button = QPushButton("Gyári lista...")
        reset_button.setToolTip("A gyári lista visszaállítása (a saját módosítások elvesznek)")
        reset_button.clicked.connect(self._reset)
        close_button = QPushButton("Bezárás")
        close_button.clicked.connect(self.accept)

        buttons = QHBoxLayout()
        buttons.addWidget(new_game_button)
        buttons.addWidget(new_category_button)
        buttons.addWidget(self.edit_button)
        buttons.addWidget(self.delete_button)
        buttons.addStretch(1)
        buttons.addWidget(reset_button)
        buttons.addWidget(close_button)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(splitter, 1)
        layout.addLayout(buttons)

        self._fill_tree()

    # ----- A fa -----

    def _fill_tree(self, select: tuple[int, int | None] | None = None) -> None:
        self.tree.blockSignals(True)
        self.tree.clear()

        bold = QFont(self.tree.font())
        bold.setBold(True)
        target: QTreeWidgetItem | None = None
        first_game: QTreeWidgetItem | None = None

        for category_index, category in enumerate(self.categories):
            category_item = QTreeWidgetItem([category.title, ""])
            category_item.setFont(0, bold)
            category_item.setData(0, POSITION_ROLE, (category_index, None))
            self.tree.addTopLevelItem(category_item)

            if select == (category_index, None):
                target = category_item

            for game_index, game in enumerate(category.games):
                title = f"{game.name} ({game.year})" if game.year else game.name
                game_item = QTreeWidgetItem([title, game.runner])
                game_item.setData(0, POSITION_ROLE, (category_index, game_index))
                category_item.addChild(game_item)
                first_game = first_game or game_item

                if select == (category_index, game_index):
                    target = game_item

            category_item.setExpanded(True)

        self.tree.resizeColumnToContents(0)
        self.tree.blockSignals(False)

        current = target or first_game or self.tree.topLevelItem(0)

        if current is not None:
            self.tree.setCurrentItem(current)
        else:
            self._on_current_changed(None, None)

    def _selected_position(self) -> tuple[int, int | None] | None:
        item = self.tree.currentItem()
        return item.data(0, POSITION_ROLE) if item is not None else None

    def _on_current_changed(self, current: QTreeWidgetItem | None, _previous) -> None:
        position = current.data(0, POSITION_ROLE) if current is not None else None
        self.edit_button.setEnabled(position is not None)
        self.delete_button.setEnabled(position is not None)

        if position is None:
            self.details.setHtml(
                "<p>A lista üres. Az <b>Új kategória...</b> gombbal kezdheted, "
                "vagy a <b>Gyári lista...</b> gombbal visszaállíthatod az alaplistát.</p>"
            )
            return

        category_index, game_index = position
        category = self.categories[category_index]

        if game_index is None:
            self.details.setHtml(self._category_html(category))
        else:
            self.details.setHtml(self._game_html(category.games[game_index], category))

    @staticmethod
    def _category_html(category: SupportedCategory) -> str:
        games = "".join(f"<li>{escape(game.name)}</li>" for game in category.games)
        return (
            f"<h3>{escape(category.title)}</h3>"
            f"<p>{escape(category.description)}</p>"
            + (f"<ul>{games}</ul>" if games else "<p><i>Ebben a kategóriában még nincs játék.</i></p>")
        )

    @staticmethod
    def _game_html(game: SupportedGame, category: SupportedCategory) -> str:
        rows = "".join(
            f"<tr><td><b>{escape(key)}</b></td><td>{escape(value)}</td></tr>"
            for key, value in game.settings
        )

        if game.profile and game.profile in PROFILES:
            profile_text = (
                f"Felvételkor a <b>{escape(PROFILES[game.profile]['label'])}</b> profil "
                "automatikusan beállítja ezeket."
            )
        elif game.runner == "DOSBox":
            profile_text = "Felvételkor a típus legyen <b>DOSBox</b>."
        else:
            profile_text = "Nincs saját profil, a beállításokat kézzel kell megadni."

        notes = "".join(f"<li>{escape(note)}</li>" for note in game.notes)

        return (
            f"<h3>{escape(game.name)}</h3>"
            f"<p><i>{escape(category.title)}</i></p>"
            f"<p>{profile_text}</p>"
            + (f"<table cellspacing='0' cellpadding='4'>{rows}</table>" if rows else "")
            + (f"<h4>Megjegyzések</h4><ul>{notes}</ul>" if notes else "")
        )

    # ----- Szerkesztés -----

    def _save(self) -> bool:
        try:
            save_categories(self.categories)
        except OSError as error:
            logger.warning("A támogatott játékok mentése nem sikerült: %s", error)
            QMessageBox.warning(self, "Mentési hiba", f"A lista mentése nem sikerült:\n\n{error}")
            return False

        return True

    def _category_index_for(self, title: str) -> int:
        """A megadott nevű kategória indexe; ha nincs ilyen, létrehozza."""

        for index, category in enumerate(self.categories):
            if category.title == title:
                return index

        self.categories.append(SupportedCategory(title=title, description="", games=[]))
        return len(self.categories) - 1

    def _new_game(self) -> None:
        position = self._selected_position()
        category_title = self.categories[position[0]].title if position else None

        dialog = SupportedGameEditDialog(self.categories, category_title=category_title, parent=self)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        category_index = self._category_index_for(dialog.category_title())
        self.categories[category_index].games.append(dialog.result_game())
        self._save()
        self._fill_tree(select=(category_index, len(self.categories[category_index].games) - 1))

    def _new_category(self) -> None:
        dialog = SupportedCategoryEditDialog(parent=self)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        if any(category.title == dialog.title() for category in self.categories):
            QMessageBox.warning(self, "Létező kategória", "Ilyen nevű kategória már van.")
            return

        self.categories.append(
            SupportedCategory(title=dialog.title(), description=dialog.description(), games=[])
        )
        self._save()
        self._fill_tree(select=(len(self.categories) - 1, None))

    def _edit_selected(self) -> None:
        position = self._selected_position()

        if position is None:
            return

        category_index, game_index = position
        category = self.categories[category_index]

        if game_index is None:
            dialog = SupportedCategoryEditDialog(category, parent=self)

            if dialog.exec() != QDialog.DialogCode.Accepted:
                return

            if dialog.title() != category.title and any(
                other.title == dialog.title() for other in self.categories
            ):
                QMessageBox.warning(self, "Létező kategória", "Ilyen nevű kategória már van.")
                return

            category.title = dialog.title()
            category.description = dialog.description()
            self._save()
            self._fill_tree(select=(category_index, None))
            return

        dialog = SupportedGameEditDialog(
            self.categories,
            game=category.games[game_index],
            category_title=category.title,
            parent=self,
        )

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        new_game = dialog.result_game()
        new_category_title = dialog.category_title()

        if new_category_title == category.title:
            category.games[game_index] = new_game
            select = (category_index, game_index)
        else:
            # Áthelyezés másik (akár új) kategóriába.
            del category.games[game_index]
            target_index = self._category_index_for(new_category_title)
            self.categories[target_index].games.append(new_game)
            select = (target_index, len(self.categories[target_index].games) - 1)

        self._save()
        self._fill_tree(select=select)

    def _delete_selected(self) -> None:
        position = self._selected_position()

        if position is None:
            return

        category_index, game_index = position
        category = self.categories[category_index]

        if game_index is None:
            count = len(category.games)
            question = f"Törlöd a(z) „{category.title}” kategóriát?"

            if count:
                question += f"\n\nA benne lévő {count} játék is törlődik a listából."
        else:
            question = f"Törlöd a listából: „{category.games[game_index].name}”?"

        answer = QMessageBox.question(
            self,
            "Törlés",
            question + "\n\n(A launcher játéklistáját és a telepített játékokat nem érinti.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        if game_index is None:
            del self.categories[category_index]
            select = (max(category_index - 1, 0), None) if self.categories else None
        else:
            del category.games[game_index]
            select = (category_index, None)

        self._save()
        self._fill_tree(select=select)

    def _reset(self) -> None:
        answer = QMessageBox.question(
            self,
            "Gyári lista",
            "Visszaállítod a gyári listát?\n\nA saját módosításaid (új, szerkesztett és "
            "törölt játékok, kategóriák) elvesznek.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            self.categories = reset_to_defaults()
        except OSError as error:
            QMessageBox.warning(self, "Hiba", f"A gyári lista visszaállítása nem sikerült:\n\n{error}")
            return

        self._fill_tree()

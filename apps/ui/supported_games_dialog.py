from __future__ import annotations

from html import escape

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from apps.core.supported_games import SUPPORTED_CATEGORIES, SupportedCategory, SupportedGame
from apps.core.wine_profiles import PROFILES


GAME_ROLE = Qt.ItemDataRole.UserRole


class SupportedGamesDialog(QDialog):
    """
    Súgó > Támogatott játékok: az eddig sikeresen kipróbált játékok, rendszer szerinti
    kategóriákban (DOS, Windows 95, Windows 10, Windows XP 64 bit), a működő beállításokkal.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setWindowTitle("Támogatott játékok")
        self.resize(900, 560)

        intro = QLabel(
            "Az eddig sikeresen kipróbált játékok. A kategória mutatja, milyen rendszeren "
            "futnak, így új játék felvételekor nem kell találgatni a Windows-verziót."
        )
        intro.setWordWrap(True)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Játék", "Futtató"])
        self.tree.setRootIsDecorated(True)
        self.tree.setMinimumWidth(320)
        self.tree.currentItemChanged.connect(self._on_current_changed)

        self.details = QTextBrowser()
        self.details.setOpenExternalLinks(False)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.tree)
        splitter.addWidget(self.details)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)

        close_button = QPushButton("Bezárás")
        close_button.clicked.connect(self.accept)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(close_button)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(splitter, 1)
        layout.addLayout(buttons)

        self._fill_tree()

    def _fill_tree(self) -> None:
        bold = QFont(self.tree.font())
        bold.setBold(True)
        first_game: QTreeWidgetItem | None = None

        for category in SUPPORTED_CATEGORIES:
            category_item = QTreeWidgetItem([category.title, ""])
            category_item.setFont(0, bold)
            category_item.setData(0, GAME_ROLE, category)
            category_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.tree.addTopLevelItem(category_item)

            for game in category.games:
                title = f"{game.name} ({game.year})" if game.year else game.name
                game_item = QTreeWidgetItem([title, game.runner])
                game_item.setData(0, GAME_ROLE, game)
                category_item.addChild(game_item)
                first_game = first_game or game_item

            category_item.setExpanded(True)

        self.tree.resizeColumnToContents(0)

        if first_game is not None:
            self.tree.setCurrentItem(first_game)

    def _on_current_changed(self, current: QTreeWidgetItem | None, _previous) -> None:
        data = current.data(0, GAME_ROLE) if current is not None else None

        if isinstance(data, SupportedGame):
            self.details.setHtml(self._game_html(data, current.parent()))
        elif isinstance(data, SupportedCategory):
            self.details.setHtml(self._category_html(data))
        else:
            self.details.clear()

    @staticmethod
    def _category_html(category: SupportedCategory) -> str:
        games = "".join(f"<li>{escape(game.name)}</li>" for game in category.games)
        return (
            f"<h3>{escape(category.title)}</h3>"
            f"<p>{escape(category.description)}</p>"
            f"<ul>{games}</ul>"
        )

    @staticmethod
    def _game_html(game: SupportedGame, category_item: QTreeWidgetItem | None) -> str:
        category = category_item.data(0, GAME_ROLE) if category_item is not None else None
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
        category_text = (
            f"<p><i>{escape(category.title)}</i></p>"
            if isinstance(category, SupportedCategory)
            else ""
        )

        return (
            f"<h3>{escape(game.name)}</h3>"
            f"{category_text}"
            f"<p>{profile_text}</p>"
            f"<table cellspacing='0' cellpadding='4'>{rows}</table>"
            + (f"<h4>Megjegyzések</h4><ul>{notes}</ul>" if notes else "")
        )

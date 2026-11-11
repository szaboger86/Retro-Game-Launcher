from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QRadioButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from apps.core.app_settings import VIEW_GRID, VIEW_LIST, load_settings, save_settings


def _placeholder_page(text: str) -> QWidget:
    page = QWidget()
    layout = QVBoxLayout(page)

    label = QLabel(text)
    label.setWordWrap(True)

    layout.addWidget(label)
    layout.addStretch()

    return page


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

        self._settings = load_settings()

        self.category_list = QListWidget()
        self.category_list.setFixedWidth(140)

        self.pages = QStackedWidget()

        self._add_category("Általános", _placeholder_page("Általános beállítások később kerülnek ide."))
        self._add_category("Megjelenés", self._build_appearance_page())
        self._add_category(
            "Wine",
            _placeholder_page("Az alapértelmezett Wine-beállítások később kerülnek ide."),
        )

        self.category_list.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.category_list.setCurrentRow(1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        body = QHBoxLayout()
        body.addWidget(self.category_list)
        body.addWidget(self.pages, 1)

        layout = QVBoxLayout(self)
        layout.addLayout(body)
        layout.addWidget(buttons)

    def _add_category(self, title: str, page: QWidget) -> None:
        self.category_list.addItem(title)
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

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(view_box)
        layout.addStretch()

        return page

    def _accept(self) -> None:
        self._settings["view_mode"] = VIEW_LIST if self.list_radio.isChecked() else VIEW_GRID
        save_settings(self._settings)
        self.accept()

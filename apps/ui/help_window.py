from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QInputDialog,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QSplitter,
    QStackedWidget,
    QTextBrowser,
    QToolBar,
    QWidget,
)

from apps.core import help_store
from apps.core.logger import get_logger


logger = get_logger(__name__)

VIEW_PAGE = 0
EDIT_PAGE = 1


class HelpWindow(QMainWindow):
    """
    Szerkeszthető súgó a programról és a játékokról (csalások, DOSBox-billentyűk,
    Wine-tippek). Külön ablak, hogy ne a főablakban foglaljon helyet. A témák
    Markdown fájlok az adatmappa help/ könyvtárában.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setWindowTitle("Súgó - játékinfók és tippek")
        self.resize(1000, 650)

        self._slug: str | None = None
        self._loading = False

        self.topic_list = QListWidget()
        self.topic_list.setMinimumWidth(220)
        self.topic_list.currentItemChanged.connect(self._on_topic_changed)

        self.viewer = QTextBrowser()
        self.viewer.setOpenExternalLinks(True)

        self.editor = QPlainTextEdit()
        self.editor.setTabChangesFocus(False)
        self.editor.textChanged.connect(self._on_text_changed)
        self.editor.document().modificationChanged.connect(self._on_text_changed)

        self.pages = QStackedWidget()
        self.pages.addWidget(self.viewer)
        self.pages.addWidget(self.editor)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.topic_list)
        splitter.addWidget(self.pages)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([240, 760])
        self.setCentralWidget(splitter)

        self._build_toolbar()
        self.reload_topics()
        self.statusBar().showMessage("A témák az adatmappa help/ könyvtárában vannak (Markdown).")

    # --- felépítés ---------------------------------------------------------

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Súgó")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        self.new_action = QAction("Új téma", self)
        self.new_action.setShortcut(QKeySequence.StandardKey.New)
        self.new_action.triggered.connect(self._new_topic)
        toolbar.addAction(self.new_action)

        self.edit_action = QAction("Szerkesztés", self)
        self.edit_action.setCheckable(True)
        self.edit_action.setShortcut("F2")
        self.edit_action.toggled.connect(self._toggle_editing)
        toolbar.addAction(self.edit_action)

        self.save_action = QAction("Mentés", self)
        self.save_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_action.triggered.connect(self._save)
        toolbar.addAction(self.save_action)

        toolbar.addSeparator()

        self.delete_action = QAction("Téma törlése", self)
        self.delete_action.triggered.connect(self._delete_topic)
        toolbar.addAction(self.delete_action)

        self._update_actions()

    def _update_actions(self) -> None:
        has_topic = self._slug is not None
        editing = self.edit_action.isChecked()

        self.edit_action.setEnabled(has_topic)
        self.save_action.setEnabled(has_topic and editing and self.editor.document().isModified())
        self.delete_action.setEnabled(has_topic)

    # --- témák -------------------------------------------------------------

    def reload_topics(self, select_slug: str | None = None) -> None:
        self._loading = True
        self.topic_list.clear()

        topics = help_store.list_topics()

        for topic in topics:
            item = QListWidgetItem(topic.title)
            item.setData(Qt.ItemDataRole.UserRole, topic.slug)
            self.topic_list.addItem(item)

        self._loading = False

        wanted = select_slug or self._slug
        row = next(
            (
                index
                for index in range(self.topic_list.count())
                if self.topic_list.item(index).data(Qt.ItemDataRole.UserRole) == wanted
            ),
            0 if topics else -1,
        )

        self._slug = None
        self.topic_list.setCurrentRow(row)

        if row == -1:
            self._show_empty()

    def _show_empty(self) -> None:
        self._slug = None
        self._set_edit_checked(False)
        self.viewer.setMarkdown("*Nincs téma. Az **Új téma** gombbal vehetsz fel egyet.*")
        self.pages.setCurrentIndex(VIEW_PAGE)
        self._update_actions()

    def _on_topic_changed(self, current: QListWidgetItem | None, previous: QListWidgetItem | None) -> None:
        if self._loading or current is None:
            return

        slug = current.data(Qt.ItemDataRole.UserRole)

        if slug == self._slug:
            return

        if not self._confirm_discard():
            # Maradunk a régi témán: a kijelölést visszaállítjuk.
            self._loading = True
            self.topic_list.setCurrentItem(previous)
            self._loading = False
            return

        self._open_topic(slug)

    def _open_topic(self, slug: str) -> None:
        try:
            text = help_store.read_topic(slug)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Súgó", f"A téma nem olvasható:\n\n{error}")
            return

        self._slug = slug
        self.viewer.setMarkdown(text)

        self._loading = True
        self.editor.setPlainText(text)
        self.editor.document().setModified(False)
        self._loading = False

        self._set_edit_checked(False)
        self.pages.setCurrentIndex(VIEW_PAGE)
        self._update_actions()

    def _set_edit_checked(self, checked: bool) -> None:
        # Jelzés nélkül, hogy ne induljon újra a _toggle_editing.
        self.edit_action.blockSignals(True)
        self.edit_action.setChecked(checked)
        self.edit_action.blockSignals(False)

    # --- szerkesztés -------------------------------------------------------

    def _on_text_changed(self) -> None:
        self._update_actions()

    def _toggle_editing(self, editing: bool) -> None:
        if editing:
            self.pages.setCurrentIndex(EDIT_PAGE)
            self.editor.setFocus()
        else:
            if not self._confirm_discard():
                self._set_edit_checked(True)
                return

            if self._slug is not None:
                self._open_topic(self._slug)  # a mentetlen szöveg elvetése, friss nézet
                return

            self.pages.setCurrentIndex(VIEW_PAGE)

        self._update_actions()

    def _is_dirty(self) -> bool:
        return self._slug is not None and self.editor.document().isModified()

    def _confirm_discard(self) -> bool:
        """Igaz, ha mehet tovább (nincs mentetlen változás, vagy mentettük / elvetettük)."""

        if not self._is_dirty():
            return True

        answer = QMessageBox.question(
            self,
            "Mentetlen változások",
            "A téma módosult. Mented a változásokat?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )

        if answer == QMessageBox.StandardButton.Save:
            return self._save()

        return answer == QMessageBox.StandardButton.Discard

    def _save(self) -> bool:
        if self._slug is None:
            return False

        try:
            topic = help_store.save_topic(self._slug, self.editor.toPlainText())
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Súgó", f"A téma mentése nem sikerült:\n\n{error}")
            return False

        self.editor.document().setModified(False)
        self.viewer.setMarkdown(self.editor.toPlainText())

        # A cím a szöveg első sorából jön, ezért a lista felirata is frissülhet.
        item = self.topic_list.currentItem()

        if item is not None and item.text() != topic.title:
            item.setText(topic.title)

        self.statusBar().showMessage("Mentve.", 3000)
        self._update_actions()
        return True

    def _new_topic(self) -> None:
        if not self._confirm_discard():
            return

        title, accepted = QInputDialog.getText(self, "Új téma", "A téma címe:")

        if not accepted or not title.strip():
            return

        try:
            topic = help_store.create_topic(title)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Súgó", f"A téma létrehozása nem sikerült:\n\n{error}")
            return

        self.reload_topics(select_slug=topic.slug)
        self.edit_action.setChecked(True)

    def _delete_topic(self) -> None:
        item = self.topic_list.currentItem()

        if item is None or self._slug is None:
            return

        answer = QMessageBox.question(
            self,
            "Téma törlése",
            f"Biztosan törlöd ezt a témát?\n\n{item.text()}\n\nA művelet nem vonható vissza.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            help_store.delete_topic(self._slug)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Súgó", f"A téma törlése nem sikerült:\n\n{error}")
            return

        self.editor.document().setModified(False)
        self._slug = None
        self.reload_topics()

    def closeEvent(self, event) -> None:
        if self._confirm_discard():
            event.accept()
        else:
            event.ignore()

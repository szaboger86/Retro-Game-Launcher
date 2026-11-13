from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPlainTextEdit,
    QSplitter,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import Qt

from apps.core.crack_installer import CrackItem


class CrackCopyDialog(QDialog):
    """
    A crack másolása előtti áttekintés: melyik fájl hová kerül (és melyiket írja
    felül), valamint a készítő .nfo/.txt leírásának szövege, mert a trükkös
    játékoknál ott áll, mit kell még kézzel megtenni.
    """

    def __init__(
        self,
        items: list[CrackItem],
        notes: str,
        target_root: Path,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.setWindowTitle("Crack / javítófájlok másolása")
        self.resize(900, 640)

        lines = []

        for item in items:
            if item.identical:
                status = "már ugyanez van ott, kimarad"
            elif item.exists:
                status = "FELÜLÍRJA (az eredeti .orig néven megmarad)"
            else:
                status = "új fájl"

            lines.append(f"{item.relative.as_posix()}  -  {status}")

        files_view = QPlainTextEdit("\n".join(lines))
        files_view.setReadOnly(True)

        notes_view = QPlainTextEdit(notes)
        notes_view.setReadOnly(True)
        notes_view.setVisible(False)  # csak kérésre jelenik meg
        notes_view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        notes_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)

        header = QLabel(
            f"Cél: {target_root}\n"
            "A felülírt fájlokról biztonsági másolat készül, a másolás később visszavonható. "
            "Egyes játékoknál a másoláson kívül kézi lépés is kell: ilyenkor a leírás "
            "(NFO) gombbal elolvashatod a készítő útmutatóját."
        )
        header.setWordWrap(True)
        header.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(files_view)
        splitter.addWidget(notes_view)
        splitter.setSizes([160, 400])

        buttons = QDialogButtonBox()

        if notes:
            notes_button = buttons.addButton(
                "Leírás (NFO) megtekintése", QDialogButtonBox.ButtonRole.ActionRole
            )
            notes_button.clicked.connect(lambda: notes_view.setVisible(not notes_view.isVisible()))

        copy_button = buttons.addButton("Másolás", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Mégse", QDialogButtonBox.ButtonRole.RejectRole)
        copy_button.setDefault(True)
        copy_button.setEnabled(any(not item.identical for item in items))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(header)
        layout.addWidget(splitter, 1)
        layout.addWidget(buttons)

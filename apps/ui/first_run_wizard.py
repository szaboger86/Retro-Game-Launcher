from __future__ import annotations

from PySide6.QtCore import QPointF, QProcess, QRectF, QThread, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QWizard,
    QWizardPage,
)

from apps.core import dependencies, midi_service, wine_mono, wine_runners
from apps.core.app_settings import load_settings, save_settings
from apps.core.logger import get_logger
from apps.ui.midi_repair import SILENT_TEXT, repair_with_dialog
from apps.ui.runner_dialog import run_runner_preparation


logger = get_logger(__name__)


class FlowDiagram(QWidget):
    """
    Egyszerű ábra a program működéséről: a játékaid -> a launcher -> a futtatók
    (DOSBox, Wine, natív). QPainterrel rajzolva, így nincs külön függősége, és
    követi a világos / sötét témát.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(560, 250)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def _box(self, painter: QPainter, rect: QRectF, title: str, subtitle: str, accent: bool = False) -> None:
        palette = self.palette()
        fill = palette.highlight().color() if accent else palette.alternateBase().color()
        text = palette.highlightedText().color() if accent else palette.text().color()
        border = palette.highlight().color() if accent else palette.mid().color()

        painter.setPen(QPen(border, 1.5))
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, 10, 10)

        painter.setPen(text)
        bold = QFont(self.font())
        bold.setBold(True)
        painter.setFont(bold)
        painter.drawText(
            QRectF(rect.left(), rect.top() + 6, rect.width(), rect.height() * 0.5),
            Qt.AlignHCenter | Qt.AlignVCenter,
            title,
        )

        small = QFont(self.font())
        small.setPointSizeF(max(7.0, small.pointSizeF() - 1.5))
        painter.setFont(small)
        painter.drawText(
            QRectF(rect.left() + 6, rect.top() + rect.height() * 0.45, rect.width() - 12, rect.height() * 0.5),
            Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
            subtitle,
        )

    def _arrow(self, painter: QPainter, start: QPointF, end: QPointF) -> None:
        color = self.palette().mid().color()
        painter.setPen(QPen(color, 2))
        painter.drawLine(start, end)

        # nyílhegy a vonal végén (vízszintes irányhoz igazítva)
        direction = 1 if end.x() >= start.x() else -1
        head = QPolygonF([
            end,
            QPointF(end.x() - 9 * direction, end.y() - 5),
            QPointF(end.x() - 9 * direction, end.y() + 5),
        ])
        painter.setBrush(color)
        painter.drawPolygon(head)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        width, height = self.width(), self.height()
        margin = 8
        box_width = (width - 2 * margin) * 0.26
        gap = (width - 2 * margin - 3 * box_width) / 2

        left = margin
        middle = left + box_width + gap
        right = middle + box_width + gap

        # bal: a játékok
        games = QRectF(left, height * 0.28, box_width, height * 0.44)
        self._box(painter, games, "Játékaid", "ISO lemezképek, telepítők, .exe fájlok, DOS-os mappák")

        # közép: a launcher
        launcher = QRectF(middle, height * 0.22, box_width, height * 0.56)
        self._box(
            painter, launcher, "Retro Game Launcher",
            "Egy lista, játékonkénti beállítások (profilok), telepítés, mentések", accent=True,
        )

        # jobb: három futtató
        runner_height = (height - 2 * margin - 2 * 10) / 3
        runners = (
            ("DOSBox", "DOS-os játékok"),
            ("Wine", "Windows-os játékok, saját prefixszel és profillal"),
            ("Natív", "Linuxos programok közvetlenül"),
        )

        for index, (title, subtitle) in enumerate(runners):
            top = margin + index * (runner_height + 10)
            rect = QRectF(right, top, box_width, runner_height)
            self._box(painter, rect, title, subtitle)
            self._arrow(
                painter,
                QPointF(middle + box_width, height * 0.5),
                QPointF(right - 2, top + runner_height / 2),
            )

        self._arrow(painter, QPointF(left + box_width, height * 0.5), QPointF(middle - 2, height * 0.5))


class WelcomePage(QWizardPage):
    def __init__(self) -> None:
        super().__init__()
        self.setTitle("Üdv a Retro Game Launcherben")
        self.setSubTitle("Régi és retro játékok egy helyen, Linuxon.")

        text = QLabel(
            "A program célja, hogy a régi DOS-os és Windows-os játékaidat egyetlen, egyszerű "
            "felületről indíthasd, és ne kelljen minden játéknál kézzel babrálni a DOSBox-szal "
            "vagy a Wine-nal.\n\n"
            "• Játékot felvehetsz önálló fájlként, telepítős játékként (ISO / telepítő) vagy "
            "játék CD-ként.\n"
            "• Minden Windows-os játék saját, elkülönített Wine-prefixet és profilt kap "
            "(Windows-verzió, DXVK, komponensek).\n"
            "• A program ellenőrzi a szükséges futtatókat, és ha kell, előkészíti őket."
        )
        text.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.addWidget(text)
        layout.addSpacing(8)
        layout.addWidget(FlowDiagram())
        layout.addStretch(1)


PAGE_WELCOME, PAGE_CHOICE, PAGE_DEPENDENCIES, PAGE_RUNNERS, PAGE_DONE = range(5)


class ChoicePage(QWizardPage):
    """
    Mire van szükséged? Ettől függ, mit telepít a varázsló: csak a DOSBox-ot,
    vagy a teljes Wine-t is. Magától nem választ, a felhasználónak kell döntenie.
    """

    def __init__(self) -> None:
        super().__init__()
        self.setTitle("Mire van szükséged?")
        self.setSubTitle("Csak az kerül fel, ami a választott játékokhoz kell.")

        self.dos_button = QRadioButton("Csak DOS-os játékok")
        dos_text = QLabel("Telepítendő: DOSBox. Kicsi, gyorsan feltelepül.")
        self.windows_button = QRadioButton("Windows- és DOS-os játékok")
        windows_text = QLabel(
            "Telepítendő: DOSBox és a teljes Wine (a 32 bites részével együtt), winetricks, "
            "fuseiso az ISO-khoz. Több száz MB; később is bármikor feltelepíthető."
        )

        for label in (dos_text, windows_text):
            label.setWordWrap(True)
            label.setContentsMargins(26, 0, 0, 0)

        self.group = QButtonGroup(self)
        self.group.addButton(self.dos_button)
        self.group.addButton(self.windows_button)
        self.group.buttonToggled.connect(lambda *_args: self.completeChanged.emit())

        saved = load_settings().get("game_support")

        if saved == dependencies.MODE_DOS:
            self.dos_button.setChecked(True)
        elif saved == dependencies.MODE_WINDOWS_DOS:
            self.windows_button.setChecked(True)

        layout = QVBoxLayout(self)
        layout.addWidget(self.dos_button)
        layout.addWidget(dos_text)
        layout.addSpacing(12)
        layout.addWidget(self.windows_button)
        layout.addWidget(windows_text)
        layout.addStretch(1)

    def mode(self) -> str | None:
        if self.dos_button.isChecked():
            return dependencies.MODE_DOS

        if self.windows_button.isChecked():
            return dependencies.MODE_WINDOWS_DOS

        return None

    def isComplete(self) -> bool:
        return self.mode() is not None

    def validatePage(self) -> bool:
        settings = load_settings()
        settings["game_support"] = self.mode()
        save_settings(settings)
        return True


class DependenciesPage(QWizardPage):
    def __init__(self) -> None:
        super().__init__()
        self.setTitle("Szükséges programok")
        self.setSubTitle("Ezeket használja a launcher a játékok futtatásához.")

        self.install_command_override: list[str] | None = None  # teszteléshez

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Program", "Állapot", "Szerep", "Mire való"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setTextInteractionFlags(Qt.TextSelectableByMouse)

        # A "nem kötelező" programok (gamescope, FluidSynth) is kellenek a teljes élményhez,
        # ezért alapból ezeket is telepíti; a jelölőnégyzettel kihagyhatók.
        self.optional_check = QCheckBox("A nem kötelező programokat is telepítse")
        self.optional_check.setChecked(True)
        self.optional_check.toggled.connect(lambda _checked: self.refresh())

        self.install_button = QPushButton("Hiányzók telepítése...")
        self.install_button.clicked.connect(self._install_missing)
        self.copy_button = QPushButton("Parancs másolása")
        self.copy_button.clicked.connect(self._copy_command)
        self.recheck_button = QPushButton("Újraellenőrzés")
        self.recheck_button.clicked.connect(self.refresh)

        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumHeight(110)
        self.output.setVisible(False)

        # A frissen telepített Debian FluidSynth-szolgáltatás hangkimenet nélkül fut.
        self.midi_label = QLabel(SILENT_TEXT)
        self.midi_label.setWordWrap(True)
        self.midi_label.setStyleSheet("color: #d9534f;")
        self.midi_button = QPushButton("MIDI-hang javítása...")
        self.midi_button.clicked.connect(self._repair_midi)
        midi_row = QHBoxLayout()
        midi_row.addWidget(self.midi_label, 1)
        midi_row.addWidget(self.midi_button)

        buttons = QHBoxLayout()
        buttons.addWidget(self.install_button)
        buttons.addWidget(self.copy_button)
        buttons.addWidget(self.recheck_button)
        buttons.addStretch(1)

        layout = QVBoxLayout(self)
        layout.addWidget(self.table)
        layout.addWidget(self.status_label)
        layout.addWidget(self.optional_check)
        layout.addLayout(buttons)
        layout.addLayout(midi_row)
        layout.addWidget(self.output)

        self._process: QProcess | None = None
        self.refresh()

    def initializePage(self) -> None:
        self.refresh()

    def _mode(self) -> str | None:
        wizard = self.wizard()
        return wizard.mode() if isinstance(wizard, FirstRunWizard) else None

    def refresh(self) -> None:
        results = dependencies.check(self._mode())
        self.table.setRowCount(len(results))

        for row, (dependency, path) in enumerate(results):
            status = "✔ megvan" if path else "✖ hiányzik"
            cells = (
                dependency.label,
                status,
                dependencies.KIND_LABELS[dependency.kind],
                dependency.purpose,
            )

            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)

                if column == 1:
                    item.setForeground(QColor("#2e9e50") if path else QColor("#d9534f"))

                self.table.setItem(row, column, item)

        self.table.resizeRowsToContents()
        self.table.setMinimumHeight(min(260, 30 * (len(results) + 1) + 10))

        silent = midi_service.audio_status() == midi_service.STATUS_SILENT
        self.midi_label.setVisible(silent)
        self.midi_button.setVisible(silent)

        packages = self._missing()
        self.install_button.setEnabled(bool(packages) and dependencies.can_install_with_apt())
        self.copy_button.setEnabled(bool(packages))

        if not packages:
            self.status_label.setText(
                "Minden szükséges program megvan."
                if self.optional_check.isChecked()
                else "Minden szükséges és ajánlott program megvan."
            )
        elif dependencies.can_install_with_apt():
            self.status_label.setText(
                "Hiányzik: " + ", ".join(packages) + "\nA telepítés rendszergazdai jelszót kér."
            )
        else:
            self.status_label.setText(
                "Hiányzik: " + ", ".join(packages) + "\nTelepítsd a rendszer csomagkezelőjével, pl.:\n"
                + dependencies.manual_command(packages)
            )

    def _repair_midi(self) -> None:
        repair_with_dialog(self)
        self.refresh()

    def _kinds(self) -> tuple[str, ...]:
        kinds = (dependencies.REQUIRED, dependencies.RECOMMENDED)

        if self.optional_check.isChecked():
            kinds += (dependencies.OPTIONAL,)

        return kinds

    def _missing(self) -> list[str]:
        return dependencies.missing_packages(self._kinds(), mode=self._mode())

    def _copy_command(self) -> None:
        packages = self._missing()

        if packages:
            QApplication.clipboard().setText(dependencies.manual_command(packages))
            self.status_label.setText(
                "A parancs a vágólapon van:\n" + dependencies.manual_command(packages)
            )

    def _install_missing(self) -> None:
        packages = self._missing()

        if not packages or self._process is not None:
            return

        command = self.install_command_override or dependencies.install_command(packages)

        answer = QMessageBox.question(
            self,
            "Programok telepítése",
            "A következő parancsot futtatom rendszergazdai joggal:\n\n"
            + " ".join(command)
            + "\n\nFolytatod?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )

        if answer != QMessageBox.Yes:
            return

        self.output.setVisible(True)
        self.output.clear()
        self.install_button.setEnabled(False)

        self._process = QProcess(self)
        self._process.setProcessChannelMode(QProcess.MergedChannels)
        self._process.readyReadStandardOutput.connect(
            lambda: self.output.appendPlainText(
                bytes(self._process.readAllStandardOutput()).decode("utf-8", errors="replace").rstrip()
            )
        )
        self._process.finished.connect(self._install_finished)
        self._process.errorOccurred.connect(
            lambda _error: self.output.appendPlainText(f"[hiba: {self._process.errorString()}]")
        )
        self._process.start(command[0], command[1:])

    def _install_finished(self, code: int, _status) -> None:
        self.output.appendPlainText(
            "[a telepítés lefutott]" if code == 0 else f"[a telepítés hibával állt le, kód: {code}]"
        )
        self._process = None
        self.refresh()


class _MonoDownload(QThread):
    """A Wine Mono telepítőjének letöltése háttérszálon (a felület ne fagyjon le)."""

    finished_with = Signal(str)  # hibaüzenet, vagy üres szöveg, ha sikerült

    def __init__(self, version: str, parent=None) -> None:
        super().__init__(parent)
        self._version = version

    def run(self) -> None:
        try:
            wine_mono.download(self._version)
        except wine_mono.WineMonoError as error:
            self.finished_with.emit(str(error))
            return

        self.finished_with.emit("")


class RunnersPage(QWizardPage):
    def __init__(self) -> None:
        super().__init__()
        self.setTitle("Wine-verziók")
        self.setSubTitle("Egyes játékprofilok saját Wine-verziót kérnek.")

        intro = QLabel(
            "Például a Crysis a Wine 10.8-staging verzióval fut megbízhatóan. A program ezeket "
            "a ~/Games/runners mappába teszi (a programcsomagból kicsomagolja, vagy letölti, "
            "és ellenőrzi a SHA256-ot).\n\n"
            "Nem kötelező most elvégezni: játéktelepítéskor a program magától előkészíti, "
            "amit a játék profilja kér."
        )
        intro.setWordWrap(True)

        self.rows: dict[str, tuple[QLabel, QPushButton]] = {}
        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addSpacing(8)

        for name in wine_runners.RUNNERS:
            row = QHBoxLayout()
            label = QLabel()
            label.setWordWrap(True)
            button = QPushButton("Előkészítés most")
            button.clicked.connect(lambda _checked=False, n=name: self._prepare(n))
            row.addWidget(label, 1)
            row.addWidget(button)
            layout.addLayout(row)
            self.rows[name] = (label, button)

        # Wine Mono (.NET): prefixenként települ, de a telepítője előre letölthető.
        layout.addSpacing(16)
        mono_title = QLabel("<b>Wine Mono (.NET-futtatókörnyezet)</b>")
        mono_intro = QLabel(
            "Néhány játéknak vagy javítócsomagnak .NET kell (pl. a Worms2 Plus beállítóprogramjai). "
            "Ilyenkor a program a játék prefixébe a használt Wine-hoz illő Wine Monót telepíti. "
            "A telepítője (kb. 80 MB) most előre letölthető a ~/.cache/wine mappába, így a játék "
            "telepítésekor már nem kell internet."
        )
        mono_intro.setWordWrap(True)
        layout.addWidget(mono_title)
        layout.addWidget(mono_intro)

        # Frissítéskor az egész tároló cserélődik (a régi elemek ne maradjanak ott lebegve).
        self._page_layout = layout
        self.mono_container = QWidget()
        layout.addWidget(self.mono_container)
        self._mono_thread: _MonoDownload | None = None

        layout.addStretch(1)
        self.refresh()

    def initializePage(self) -> None:
        self.refresh()

    def _refresh_mono(self) -> None:
        container = QWidget()
        box = QVBoxLayout(container)
        box.setContentsMargins(0, 0, 0, 0)

        old = self.mono_container
        self._page_layout.replaceWidget(old, container)
        old.hide()
        old.deleteLater()
        self.mono_container = container

        versions = wine_mono.wine_versions()

        if not versions:
            note = QLabel("Még nincs Wine a gépen: előbb a Wine-t kell telepíteni (előző oldal).")
            note.setWordWrap(True)
            box.addWidget(note)
            return

        downloading = self._mono_thread is not None and self._mono_thread.isRunning()

        for title, bin_dir in versions:
            version = wine_mono.required_version(bin_dir)
            row = QHBoxLayout()
            label = QLabel()
            label.setWordWrap(True)
            row.addWidget(label, 1)

            if version is None:
                label.setText(f"{title}: nem derült ki, melyik Wine Mono kell hozzá.")
            elif wine_mono.cached_file(version) is not None:
                label.setText(f"{title}: Wine Mono {version} ✔ letöltve")
            else:
                label.setText(f"{title}: Wine Mono {version} letölthető (kb. 80 MB)")
                button = QPushButton("Letöltés most")
                button.setEnabled(not downloading)
                button.clicked.connect(lambda _checked=False, v=version: self._download_mono(v))
                row.addWidget(button)

            box.addLayout(row)

    def _download_mono(self, version: str) -> None:
        self._mono_thread = _MonoDownload(version, self)
        self._mono_thread.finished_with.connect(self._mono_downloaded)
        self._mono_thread.start()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        self._refresh_mono()

    def _mono_downloaded(self, error: str) -> None:
        QApplication.restoreOverrideCursor()

        if error:
            QMessageBox.warning(self, "Wine Mono", f"A letöltés nem sikerült:\n\n{error}")

        self._refresh_mono()

    def refresh(self) -> None:
        self._refresh_mono()

        for name, (label, button) in self.rows.items():
            info = wine_runners.RUNNERS[name]
            size_mb = round(info.size / 1_000_000)

            if wine_runners.is_installed(name):
                text, enabled = f"{name}: ✔ megvan", False
            elif wine_runners.bundled_archive(name) is not None:
                text, enabled = f"{name}: a programcsomagban megvan, kicsomagolható (kb. {size_mb} MB)", True
            else:
                text, enabled = f"{name}: letölthető (kb. {size_mb} MB)", True

            label.setText(text)
            button.setEnabled(enabled)

    def _prepare(self, name: str) -> None:
        cancelled, error = run_runner_preparation(self.window(), name)

        if error:
            QMessageBox.warning(self, "Wine-verzió", f"Az előkészítés nem sikerült:\n\n{error}")

        self.refresh()


class DonePage(QWizardPage):
    def __init__(self) -> None:
        super().__init__()
        self.setTitle("Kész")
        self.setSubTitle("A program használatra kész.")

        text = QLabel(
            "Első lépésként vegyél fel egy játékot az <b>Új játék</b> gombbal.<br><br>"
            "• Telepítős játéknál tallózd be az ISO-t vagy a telepítőt: a program létrehozza a "
            "prefixet, elindítja a telepítést, és megkeresi a játékot.<br>"
            "• Egy játék beállításai a jobb gombos <b>Tulajdonságok</b> ablakban vannak "
            "(Wine-profil, mappa, crack / javítófájlok).<br>"
            "• Tippek, csalások, DOSBox-billentyűk: <b>Súgó → Játékinfók és tippek</b> (F1).<br>"
            "• Ezt a varázslót a <b>Súgó</b> menüből bármikor újra megnyithatod."
        )
        text.setWordWrap(True)
        text.setTextFormat(Qt.RichText)

        layout = QVBoxLayout(self)
        layout.addWidget(text)
        layout.addStretch(1)


class FirstRunWizard(QWizard):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setWindowTitle("Retro Game Launcher - első lépések")
        self.setWizardStyle(QWizard.ModernStyle)
        self.setOption(QWizard.NoBackButtonOnStartPage, True)
        self.setMinimumSize(760, 560)

        self.choice_page = ChoicePage()
        self.dependencies_page = DependenciesPage()

        self.setPage(PAGE_WELCOME, WelcomePage())
        self.setPage(PAGE_CHOICE, self.choice_page)
        self.setPage(PAGE_DEPENDENCIES, self.dependencies_page)
        self.setPage(PAGE_RUNNERS, RunnersPage())
        self.setPage(PAGE_DONE, DonePage())

        self.setButtonText(QWizard.NextButton, "Tovább >")
        self.setButtonText(QWizard.BackButton, "< Vissza")
        self.setButtonText(QWizard.FinishButton, "Befejezés")
        self.setButtonText(QWizard.CancelButton, "Mégse")

    def mode(self) -> str | None:
        return self.choice_page.mode()

    def nextId(self) -> int:
        # Csak DOS-os játékokhoz nem kell Wine-verzió: a Wine-oldal kimarad.
        if self.currentId() == PAGE_DEPENDENCIES and self.mode() == dependencies.MODE_DOS:
            return PAGE_DONE

        return super().nextId()


def mark_first_run_done() -> None:
    settings = load_settings()
    settings["first_run_done"] = True
    save_settings(settings)


def run_first_run_wizard(parent: QWidget | None = None) -> None:
    """Megmutatja a varázslót; befejezésekor és megszakításakor sem jelenik meg újra magától."""

    wizard = FirstRunWizard(parent)
    wizard.exec()
    mark_first_run_done()


def maybe_show_first_run(parent: QWidget | None = None) -> None:
    if not load_settings().get("first_run_done"):
        run_first_run_wizard(parent)

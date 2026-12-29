from __future__ import annotations

from PySide6.QtCore import QEventLoop, QThread, Signal
from PySide6.QtWidgets import QMessageBox, QProgressDialog, QWidget

from apps.core import wine_runners
from apps.core.logger import get_logger


logger = get_logger(__name__)


class _RunnerWorker(QThread):
    progress = Signal(int, int, str)

    def __init__(self, name: str, parent=None) -> None:
        super().__init__(parent)
        self._name = name
        self._cancel = False
        self.error: str | None = None

    def cancel(self) -> None:
        self._cancel = True

    @property
    def was_cancelled(self) -> bool:
        return self._cancel

    def run(self) -> None:
        try:
            wine_runners.ensure_runner(
                self._name,
                lambda done, total, message: self.progress.emit(done, total, message),
                lambda: self._cancel,
            )
        except wine_runners.RunnerError as error:
            self.error = str(error)
        except Exception as error:  # váratlan hiba ne ejtse ki a felületet
            logger.exception("A Wine-runner előkészítése váratlanul megszakadt")
            self.error = str(error)


def run_runner_preparation(window: QWidget | None, name: str) -> tuple[bool, str | None]:
    """
    Előkészíti a runnert (kicsomagolás / letöltés) folyamatjelzővel. Visszaadja:
    (a felhasználó megszakította-e, hibaüzenet vagy None).
    """

    dialog = QProgressDialog("Előkészítés...", "Mégse", 0, 100, window)
    dialog.setWindowTitle("Wine-verzió előkészítése")
    dialog.setMinimumDuration(0)
    dialog.setAutoClose(False)
    dialog.setAutoReset(False)
    dialog.setValue(0)

    worker = _RunnerWorker(name, window)
    loop = QEventLoop()

    def update(done: int, total: int, message: str) -> None:
        dialog.setLabelText(message)
        dialog.setValue(done * 100 // total if total else 0)

    worker.progress.connect(update)
    worker.finished.connect(loop.quit)
    dialog.canceled.connect(worker.cancel)
    dialog.show()
    worker.start()
    loop.exec()
    worker.wait()

    # A QProgressDialog bezárása "mégse" jelzést küldene: előbb rögzítjük, hogy a
    # felhasználó tényleg megszakította-e, és csak utána kötjük le és zárjuk be.
    cancelled = worker.was_cancelled
    dialog.canceled.disconnect()
    dialog.close()

    return cancelled, worker.error



def ensure_wine_runner_gui(window: QWidget | None, game: dict) -> bool:
    """
    Ha a játék profilja olyan Wine-verziót kér, ami még nincs meg, megkérdezi, hogy
    előkészítse-e (a programcsomagból kicsomagolja, vagy letölti), és folyamatjelzőt mutat.

    Igaz, ha mehet tovább (megvan a Wine, vagy a felhasználó a rendszer Wine-ját választotta,
    vagy hiba esetén a rendszer Wine-ja marad); hamis, ha a felhasználó megszakította.
    """

    from apps.core.wine_settings import uses_umu

    # umu alatt a Protont a umu hozza, a profil Wine-verziója nem kell.
    if uses_umu(game):
        return True

    name = wine_runners.needed_runner(game.get("wine_settings"))

    if name is None or window is None:
        return True

    info = wine_runners.RUNNERS[name]
    size_mb = round(info.size / 1_000_000)

    if wine_runners.bundled_archive(name) is not None:
        how = f"A programcsomagban megvan, kicsomagolom a ~/Games/runners mappába (kb. {size_mb} MB tömörítve)."
    else:
        how = f"Letöltöm (kb. {size_mb} MB):\n{info.url}"

    answer = QMessageBox.question(
        window,
        "Wine-verzió szükséges",
        f"A(z) {game.get('name', 'játék')} profilja a(z) {name} Wine-verziót kéri, ami még nincs meg.\n\n"
        f"{how}\n\nEllenőrzöm a fájl SHA256-ját is. Folytatod? "
        "(Nemmel a rendszer Wine-ja marad, de egyes játékok így nem indulnak.)",
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.Yes,
    )

    if answer != QMessageBox.Yes:
        return True

    cancelled, error = run_runner_preparation(window, name)

    if cancelled:
        return False

    if error:
        QMessageBox.warning(
            window,
            "Wine-verzió",
            f"A Wine-verzió előkészítése nem sikerült:\n\n{error}\n\n"
            "A rendszer Wine-ja marad, de egyes játékok így nem biztos, hogy elindulnak.",
        )

    return True

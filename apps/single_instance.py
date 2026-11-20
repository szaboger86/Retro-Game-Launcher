"""
Retro Game Launcher - egyszerre csak egy főablak (adatmappánként)

Két egyszerre futó launcher két külön játéklistát tart a memóriában, és a
később mentő felülírja a másik változásait (2026-11-20: az egyikben törölt Red
Alert a másikból visszakerült a listába, a prefixe nélkül). Ezért a második
indítás csak előhozza a már futó példány ablakát, és kilép.

Helyi socket (QLocalServer) az adatmappához kötött névvel: a dev, a preview és
a stabil változat (külön adatmappa) egymás mellett futhat. A parancsikonok
`--launch` indítására nem vonatkozik.
"""

from __future__ import annotations

import hashlib
import os

from PySide6.QtCore import QObject
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from apps.core.game_store import APP_DATA_DIR
from apps.core.logger import get_logger


logger = get_logger(__name__)

_ACTIVATE = b"activate"


def _server_name() -> str:
    digest = hashlib.sha1(str(APP_DATA_DIR.resolve()).encode()).hexdigest()[:12]
    return f"retro-game-launcher-{os.getuid()}-{digest}"


def notify_running_instance(timeout_ms: int = 1000) -> bool:
    """Igaz, ha már fut egy példány (és jelzett neki, hogy hozza elő az ablakát)."""

    socket = QLocalSocket()
    socket.connectToServer(_server_name())

    if not socket.waitForConnected(timeout_ms):
        return False

    socket.write(_ACTIVATE)
    socket.flush()
    socket.waitForBytesWritten(timeout_ms)
    socket.disconnectFromServer()
    return True


class InstanceServer(QObject):
    """A futó példány oldala: a második indítás jelzésére előhozza az ablakot."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)

        self._window = None
        self._server = QLocalServer(self)
        name = _server_name()

        if not self._server.listen(name):
            # Egy összeomlott példány bent hagyott socketfájlja: eltávolítás, újra.
            QLocalServer.removeServer(name)

            if not self._server.listen(name):
                logger.warning("Az egypéldányos figyelő nem indult el: %s", self._server.errorString())

        self._server.newConnection.connect(self._on_connection)

    def set_window(self, window) -> None:
        self._window = window

    def _on_connection(self) -> None:
        while self._server.hasPendingConnections():
            connection = self._server.nextPendingConnection()
            connection.readyRead.connect(lambda c=connection: self._on_message(c))
            connection.disconnected.connect(connection.deleteLater)

    def _on_message(self, connection) -> None:
        if bytes(connection.readAll()).startswith(_ACTIVATE) and self._window is not None:
            logger.info("Második indítás: a futó példány ablaka előtérbe kerül.")
            window = self._window
            window.showNormal() if window.isMinimized() else window.show()
            window.raise_()
            window.activateWindow()

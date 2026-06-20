"""TCP client that receives events and dispatches them to an input injector."""

from __future__ import annotations

import socket
import time
from typing import Protocol

from shared.events import HEARTBEAT
from shared.logger import setup_logger
from shared.serializer import SerializerError, deserialize_event

LOGGER = setup_logger("multi_input_sync.client", "client.log")


class EventInjector(Protocol):
    """Protocol implemented by concrete input injectors."""

    def handle_event(self, event: dict) -> None:
        """Inject or ignore one decoded event."""


class MultiInputClient:
    """Maintain a server connection and replay received input events."""

    def __init__(
        self,
        server_host: str,
        server_port: int,
        injector: EventInjector,
        *,
        reconnect_interval_seconds: int = 3,
        socket_timeout_seconds: int = 15,
    ) -> None:
        self._server_host = server_host
        self._server_port = server_port
        self._injector = injector
        self._reconnect_interval_seconds = reconnect_interval_seconds
        self._socket_timeout_seconds = socket_timeout_seconds
        self._running = False

    def run_forever(self) -> None:
        """Connect and keep reconnecting until stop() is called."""
        self._running = True
        while self._running:
            try:
                self._connect_and_read()
            except OSError as exc:
                LOGGER.warning("Connection failed: %s", exc)
            except Exception:
                LOGGER.exception("Unexpected client error")

            if self._running:
                LOGGER.info("Reconnecting in %s seconds", self._reconnect_interval_seconds)
                time.sleep(self._reconnect_interval_seconds)

    def stop(self) -> None:
        """Request the reconnect loop to stop."""
        self._running = False

    def _connect_and_read(self) -> None:
        LOGGER.info("Connecting to %s:%s", self._server_host, self._server_port)
        with socket.create_connection((self._server_host, self._server_port), timeout=10) as sock:
            sock.settimeout(self._socket_timeout_seconds)
            LOGGER.info("Connected to server")
            with sock.makefile("rb") as stream:
                while self._running:
                    line = stream.readline()
                    if not line:
                        raise ConnectionError("server closed the connection")
                    self._handle_line(line)

    def _handle_line(self, line: bytes) -> None:
        try:
            event = deserialize_event(line)
        except SerializerError as exc:
            LOGGER.warning("Ignoring invalid event: %s", exc)
            return

        if event["type"] == HEARTBEAT:
            LOGGER.debug("Heartbeat received")
            return

        try:
            self._injector.handle_event(event)
        except Exception:
            LOGGER.exception("Injector failed for event type %s", event.get("type"))


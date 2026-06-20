"""Threaded TCP server that broadcasts input events to connected clients."""

from __future__ import annotations

import queue
import socket
import threading
from dataclasses import dataclass, field
from typing import Any

from shared.events import InputEvent, create_heartbeat
from shared.logger import setup_logger
from shared.serializer import serialize_event

LOGGER = setup_logger("multi_input_sync.server", "server.log")


@dataclass(slots=True)
class ClientConnection:
    """A connected client with its own outbound queue and writer thread."""

    socket: socket.socket
    address: tuple[str, int]
    queue_size: int
    active: bool = True
    outbound: queue.Queue[str] = field(init=False)
    writer_thread: threading.Thread | None = None

    def __post_init__(self) -> None:
        self.outbound = queue.Queue(maxsize=self.queue_size)


class MultiInputServer:
    """Accept clients and broadcast serialized events without a fixed limit."""

    def __init__(
        self,
        host: str,
        port: int,
        *,
        client_queue_size: int = 1000,
        heartbeat_interval_seconds: int = 5,
    ) -> None:
        self._host = host
        self._port = port
        self._client_queue_size = client_queue_size
        self._heartbeat_interval_seconds = heartbeat_interval_seconds
        self._clients: list[ClientConnection] = []
        self._clients_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._server_socket: socket.socket | None = None
        self._accept_thread: threading.Thread | None = None
        self._heartbeat_thread: threading.Thread | None = None

    def start(self) -> None:
        """Bind the TCP socket and start accept and heartbeat workers."""
        self._server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server_socket.bind((self._host, self._port))
        self._server_socket.listen()
        self._server_socket.settimeout(1.0)

        self._accept_thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._accept_thread.start()

        self._heartbeat_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
        self._heartbeat_thread.start()
        LOGGER.info("Server listening on %s:%s", self._host, self._port)

    def stop(self) -> None:
        """Stop workers and close all client sockets."""
        self._stop_event.set()
        if self._server_socket is not None:
            self._server_socket.close()

        with self._clients_lock:
            clients = list(self._clients)

        for client in clients:
            self._remove_client(client)

        LOGGER.info("Server stopped")

    def broadcast(self, event: InputEvent | dict[str, Any]) -> None:
        """Send one event to every connected client, preserving per-client order.

        Each client owns a queue and writer thread, so a slow socket only blocks
        its own writer. If the queue is full, the oldest item is discarded as a
        deliberate MVP tradeoff. This can lose key_up or mouse_up events and
        leave state pressed on that client; production code should add typed
        coalescing or disconnect the slow client instead.
        """
        try:
            message = serialize_event(event)
        except Exception:
            LOGGER.exception("Skipping invalid event during broadcast")
            return

        with self._clients_lock:
            clients = list(self._clients)

        for client in clients:
            if not client.active:
                continue
            self._enqueue_or_drop_oldest(client, message)

    def _accept_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                client_socket, address = self._server_socket.accept()  # type: ignore[union-attr]
            except socket.timeout:
                continue
            except OSError:
                break

            client = ClientConnection(
                socket=client_socket,
                address=address,
                queue_size=self._client_queue_size,
            )
            client.writer_thread = threading.Thread(
                target=self._client_writer_loop,
                args=(client,),
                daemon=True,
            )
            with self._clients_lock:
                self._clients.append(client)
            client.writer_thread.start()
            LOGGER.info("Client connected: %s:%s", *address)

    def _client_writer_loop(self, client: ClientConnection) -> None:
        while client.active and not self._stop_event.is_set():
            try:
                message = client.outbound.get(timeout=1.0)
            except queue.Empty:
                continue

            try:
                client.socket.sendall(message.encode("utf-8"))
            except OSError:
                LOGGER.warning("Client disconnected during send: %s:%s", *client.address)
                self._remove_client(client)
                return

    def _heartbeat_loop(self) -> None:
        while not self._stop_event.wait(self._heartbeat_interval_seconds):
            self.broadcast(create_heartbeat())

    def _enqueue_or_drop_oldest(self, client: ClientConnection, message: str) -> None:
        try:
            client.outbound.put_nowait(message)
            return
        except queue.Full:
            pass

        try:
            client.outbound.get_nowait()
            LOGGER.warning("Dropped oldest queued event for slow client %s:%s", *client.address)
        except queue.Empty:
            pass

        try:
            client.outbound.put_nowait(message)
        except queue.Full:
            LOGGER.warning("Could not enqueue event for slow client %s:%s", *client.address)

    def _remove_client(self, client: ClientConnection) -> None:
        client.active = False
        try:
            client.socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            client.socket.close()
        except OSError:
            pass

        with self._clients_lock:
            if client in self._clients:
                self._clients.remove(client)

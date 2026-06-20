"""Entrypoint for running a Multi Input Sync Windows client."""

from __future__ import annotations

from client.client import LOGGER, MultiInputClient
from client.injector import WindowsInputInjector
from server.config import load_config


def main() -> None:
    """Start a reconnecting client that injects received input events."""
    config = load_config()
    client_config = config["client"]
    injector = WindowsInputInjector()
    client = MultiInputClient(
        client_config["server_host"],
        int(client_config["server_port"]),
        injector,
        reconnect_interval_seconds=int(client_config["reconnect_interval_seconds"]),
        socket_timeout_seconds=int(client_config["socket_timeout_seconds"]),
    )

    try:
        client.run_forever()
    except KeyboardInterrupt:
        LOGGER.info("Shutdown requested by Ctrl+C")
        client.stop()


if __name__ == "__main__":
    main()


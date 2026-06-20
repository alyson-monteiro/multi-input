"""Entrypoint for running the Multi Input Sync server."""

from __future__ import annotations

import time

from server.capture import InputCapture
from server.config import load_config
from server.server import LOGGER, MultiInputServer


def main() -> None:
    """Start TCP server and global input capture until Ctrl+C."""
    config = load_config()
    server_config = config["server"]
    capture_config = config["capture"]

    server = MultiInputServer(
        server_config["host"],
        int(server_config["port"]),
        client_queue_size=int(server_config["client_queue_size"]),
        heartbeat_interval_seconds=int(server_config["heartbeat_interval_seconds"]),
    )
    capture = InputCapture(
        on_event=server.broadcast,
        enabled_keyboard=bool(capture_config["enabled_keyboard"]),
        enabled_mouse=bool(capture_config["enabled_mouse"]),
    )

    try:
        server.start()
        capture.start()
        LOGGER.info("Input capture started. Press Ctrl+C to stop.")
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        LOGGER.info("Shutdown requested by Ctrl+C")
    finally:
        capture.stop()
        server.stop()


if __name__ == "__main__":
    main()


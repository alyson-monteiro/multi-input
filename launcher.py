"""Tkinter launcher for choosing server or client mode."""

from __future__ import annotations

import logging
import queue
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

from client.client import MultiInputClient
from client.injector import WindowsInputInjector
from server.capture import InputCapture
from server.config import load_config
from server.server import MultiInputServer


class QueueLogHandler(logging.Handler):
    """Forward log records to the Tkinter UI through a thread-safe queue."""

    def __init__(self, log_queue: queue.Queue[str]) -> None:
        super().__init__()
        self._log_queue = log_queue
        self.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )

    def emit(self, record: logging.LogRecord) -> None:
        self._log_queue.put(self.format(record))


class MultiInputSyncApp:
    """Small desktop UI that starts the existing server or client components."""

    def __init__(self, root: tk.Tk) -> None:
        self._root = root
        self._root.title("Multi Input Sync")
        self._root.geometry("760x560")
        self._root.minsize(680, 500)

        self._config = load_config()
        self._server: MultiInputServer | None = None
        self._capture: InputCapture | None = None
        self._client: MultiInputClient | None = None
        self._worker: threading.Thread | None = None
        self._mode: str | None = None
        self._log_queue: queue.Queue[str] = queue.Queue()

        self._install_log_handler()
        self._build_ui()
        self._root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._root.after(150, self._drain_logs)

    def _install_log_handler(self) -> None:
        handler = QueueLogHandler(self._log_queue)
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.INFO)
        root_logger.addHandler(handler)

        for logger_name in ("multi_input_sync.server", "multi_input_sync.client"):
            logger = logging.getLogger(logger_name)
            logger.setLevel(logging.INFO)
            logger.addHandler(handler)

    def _build_ui(self) -> None:
        main = ttk.Frame(self._root, padding=16)
        main.pack(fill=tk.BOTH, expand=True)

        title = ttk.Label(main, text="Multi Input Sync", font=("Segoe UI", 18, "bold"))
        title.pack(anchor=tk.W)

        notebook = ttk.Notebook(main)
        notebook.pack(fill=tk.X, pady=(14, 10))

        server_tab = ttk.Frame(notebook, padding=12)
        client_tab = ttk.Frame(notebook, padding=12)
        notebook.add(server_tab, text="Servidor")
        notebook.add(client_tab, text="Cliente")

        self._server_host = tk.StringVar(value=self._config["server"]["host"])
        self._server_port = tk.StringVar(value=str(self._config["server"]["port"]))
        self._capture_keyboard = tk.BooleanVar(value=self._config["capture"]["enabled_keyboard"])
        self._capture_mouse = tk.BooleanVar(value=self._config["capture"]["enabled_mouse"])

        self._client_host = tk.StringVar(value=self._config["client"]["server_host"])
        self._client_port = tk.StringVar(value=str(self._config["client"]["server_port"]))
        self._reconnect_interval = tk.StringVar(
            value=str(self._config["client"]["reconnect_interval_seconds"])
        )

        self._add_labeled_entry(server_tab, "Host", self._server_host, 0)
        self._add_labeled_entry(server_tab, "Porta", self._server_port, 1)
        ttk.Checkbutton(
            server_tab,
            text="Capturar teclado",
            variable=self._capture_keyboard,
        ).grid(row=2, column=1, sticky=tk.W, pady=4)
        ttk.Checkbutton(
            server_tab,
            text="Capturar mouse",
            variable=self._capture_mouse,
        ).grid(row=3, column=1, sticky=tk.W, pady=4)

        self._add_labeled_entry(client_tab, "IP do servidor", self._client_host, 0)
        self._add_labeled_entry(client_tab, "Porta", self._client_port, 1)
        self._add_labeled_entry(client_tab, "Reconectar em segundos", self._reconnect_interval, 2)

        controls = ttk.Frame(main)
        controls.pack(fill=tk.X, pady=(2, 10))

        self._start_server_button = ttk.Button(
            controls,
            text="Iniciar como Servidor",
            command=self._start_server,
        )
        self._start_server_button.pack(side=tk.LEFT)

        self._start_client_button = ttk.Button(
            controls,
            text="Iniciar como Cliente",
            command=self._start_client,
        )
        self._start_client_button.pack(side=tk.LEFT, padx=8)

        self._stop_button = ttk.Button(
            controls,
            text="Parar",
            command=self._stop_current,
            state=tk.DISABLED,
        )
        self._stop_button.pack(side=tk.LEFT)

        self._status = tk.StringVar(value="Parado")
        ttk.Label(controls, textvariable=self._status).pack(side=tk.RIGHT)

        self._logs = scrolledtext.ScrolledText(main, height=18, state=tk.DISABLED)
        self._logs.pack(fill=tk.BOTH, expand=True)

    def _add_labeled_entry(
        self,
        parent: ttk.Frame,
        label: str,
        variable: tk.StringVar,
        row: int,
    ) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky=tk.W, padx=(0, 8), pady=4)
        entry = ttk.Entry(parent, textvariable=variable, width=36)
        entry.grid(row=row, column=1, sticky=tk.EW, pady=4)
        parent.columnconfigure(1, weight=1)

    def _start_server(self) -> None:
        if self._mode is not None:
            return

        server: MultiInputServer | None = None
        capture: InputCapture | None = None
        try:
            port = self._parse_port(self._server_port.get())
            server = MultiInputServer(
                self._server_host.get().strip() or "0.0.0.0",
                port,
                client_queue_size=int(self._config["server"]["client_queue_size"]),
                heartbeat_interval_seconds=int(
                    self._config["server"]["heartbeat_interval_seconds"]
                ),
            )
            capture = InputCapture(
                on_event=server.broadcast,
                enabled_keyboard=self._capture_keyboard.get(),
                enabled_mouse=self._capture_mouse.get(),
            )
            server.start()
            capture.start()
        except Exception as exc:
            if capture is not None:
                capture.stop()
            if server is not None:
                server.stop()
            messagebox.showerror("Erro ao iniciar servidor", str(exc))
            return

        self._server = server
        self._capture = capture
        self._mode = "server"
        self._set_running_state("Servidor rodando")
        logging.getLogger(__name__).info("Servidor iniciado pela interface")

    def _start_client(self) -> None:
        if self._mode is not None:
            return

        try:
            port = self._parse_port(self._client_port.get())
            reconnect = max(1, int(self._reconnect_interval.get()))
            server_host = self._client_host.get().strip()
            if not server_host:
                raise ValueError("Informe o IP do servidor")
            injector = WindowsInputInjector()
            client = MultiInputClient(
                server_host,
                port,
                injector,
                reconnect_interval_seconds=reconnect,
                socket_timeout_seconds=int(self._config["client"]["socket_timeout_seconds"]),
            )
        except Exception as exc:
            messagebox.showerror("Erro ao iniciar cliente", str(exc))
            return

        self._client = client
        self._mode = "client"
        self._worker = threading.Thread(target=client.run_forever, daemon=True)
        self._worker.start()
        self._set_running_state("Cliente rodando")
        logging.getLogger(__name__).info("Cliente iniciado pela interface")

    def _stop_current(self) -> None:
        if self._client is not None:
            self._client.stop()
            self._client = None

        if self._capture is not None:
            self._capture.stop()
            self._capture = None

        if self._server is not None:
            self._server.stop()
            self._server = None

        self._mode = None
        self._set_stopped_state()
        logging.getLogger(__name__).info("Execucao parada pela interface")

    def _set_running_state(self, status: str) -> None:
        self._status.set(status)
        self._start_server_button.configure(state=tk.DISABLED)
        self._start_client_button.configure(state=tk.DISABLED)
        self._stop_button.configure(state=tk.NORMAL)

    def _set_stopped_state(self) -> None:
        self._status.set("Parado")
        self._start_server_button.configure(state=tk.NORMAL)
        self._start_client_button.configure(state=tk.NORMAL)
        self._stop_button.configure(state=tk.DISABLED)

    def _drain_logs(self) -> None:
        while True:
            try:
                message = self._log_queue.get_nowait()
            except queue.Empty:
                break
            self._logs.configure(state=tk.NORMAL)
            self._logs.insert(tk.END, message + "\n")
            self._logs.see(tk.END)
            self._logs.configure(state=tk.DISABLED)
        self._root.after(150, self._drain_logs)

    def _on_close(self) -> None:
        self._stop_current()
        self._root.destroy()

    def _parse_port(self, raw_port: str) -> int:
        port = int(raw_port)
        if port < 1 or port > 65535:
            raise ValueError("Porta deve estar entre 1 e 65535")
        return port


def main() -> None:
    """Run the graphical launcher."""
    root = tk.Tk()
    MultiInputSyncApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

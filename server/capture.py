"""Global keyboard and mouse capture using pynput hooks.

The server only captures local input and broadcasts it. It does not inject input
locally, which avoids a local feedback loop. In a lab where the server is also
controlled by another input-sync tool, injected events may still be captured by
Windows hooks; that scenario needs a future event-origin filter.
"""

from __future__ import annotations

import ctypes
from collections.abc import Callable
from typing import Any

from shared.events import (
    KEY_DOWN,
    KEY_UP,
    MOUSE_DOWN,
    MOUSE_UP,
    create_key_event,
    create_mouse_button,
    create_mouse_move,
    create_mouse_wheel,
)

try:
    from pynput import keyboard, mouse
except ImportError:  # pragma: no cover - exercised only when dependency is absent.
    keyboard = None
    mouse = None


class InputCapture:
    """Capture global input events and emit normalized events to a callback."""

    def __init__(
        self,
        on_event: Callable[[Any], None],
        *,
        enabled_keyboard: bool = True,
        enabled_mouse: bool = True,
    ) -> None:
        self._on_event = on_event
        self._enabled_keyboard = enabled_keyboard
        self._enabled_mouse = enabled_mouse
        self._keyboard_listener: Any | None = None
        self._mouse_listener: Any | None = None

    def start(self) -> None:
        """Start configured global input listeners in background threads."""
        if keyboard is None or mouse is None:
            raise RuntimeError("pynput is required for global input capture")

        if self._enabled_keyboard:
            self._keyboard_listener = keyboard.Listener(
                on_press=self._on_key_down,
                on_release=self._on_key_up,
            )
            self._keyboard_listener.start()

        if self._enabled_mouse:
            self._mouse_listener = mouse.Listener(
                on_move=self._on_mouse_move,
                on_click=self._on_mouse_click,
                on_scroll=self._on_mouse_scroll,
            )
            self._mouse_listener.start()

    def stop(self) -> None:
        """Stop active listeners if they have been started."""
        if self._keyboard_listener is not None:
            self._keyboard_listener.stop()
        if self._mouse_listener is not None:
            self._mouse_listener.stop()

    def _on_mouse_move(self, x: int, y: int) -> None:
        width, height = _get_primary_screen_size()
        self._on_event(create_mouse_move(x, y, screen_width=width, screen_height=height))

    def _on_mouse_click(self, _x: int, _y: int, button: Any, pressed: bool) -> None:
        button_name = _normalize_mouse_button(button)
        if button_name is None:
            return
        event_type = MOUSE_DOWN if pressed else MOUSE_UP
        self._on_event(create_mouse_button(event_type, button_name))

    def _on_mouse_scroll(self, _x: int, _y: int, dx: int, dy: int) -> None:
        self._on_event(create_mouse_wheel(dx, dy))

    def _on_key_down(self, key: Any) -> None:
        key_name, vk = _normalize_key(key)
        self._on_event(create_key_event(KEY_DOWN, key_name, vk))

    def _on_key_up(self, key: Any) -> None:
        key_name, vk = _normalize_key(key)
        self._on_event(create_key_event(KEY_UP, key_name, vk))


def _normalize_mouse_button(button: Any) -> str | None:
    name = getattr(button, "name", str(button).split(".")[-1])
    if name in {"left", "right", "middle"}:
        return name
    return None


def _normalize_key(key: Any) -> tuple[str, int | None]:
    char = getattr(key, "char", None)
    vk = getattr(key, "vk", None)
    if char:
        return char, vk

    value = getattr(key, "value", None)
    if vk is None and value is not None:
        vk = getattr(value, "vk", None)

    name = getattr(key, "name", None)
    return name or str(key), vk


def _get_primary_screen_size() -> tuple[int, int]:
    user32 = ctypes.windll.user32
    return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))


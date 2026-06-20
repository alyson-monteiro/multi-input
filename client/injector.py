"""Windows input injection through ctypes and SendInput.

SendInput expects absolute mouse positions in the 0..65535 coordinate space.
This MVP converts the received absolute server coordinates using the local
primary monitor dimensions. It assumes equal resolution, scaling and monitor
layout between server and clients. Different keyboard layouts may also produce
different characters for the same virtual-key code.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from shared.events import KEY_DOWN, KEY_UP, MOUSE_DOWN, MOUSE_MOVE, MOUSE_UP, MOUSE_WHEEL

ULONG_PTR = ctypes.c_size_t
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

KEYEVENTF_KEYUP = 0x0002

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x01000
MOUSEEVENTF_ABSOLUTE = 0x8000
WHEEL_DELTA = 120


class MouseInput(ctypes.Structure):
    """ctypes representation of Windows MOUSEINPUT."""

    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KeyboardInput(ctypes.Structure):
    """ctypes representation of Windows KEYBDINPUT."""

    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HardwareInput(ctypes.Structure):
    """ctypes representation of Windows HARDWAREINPUT."""

    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class InputUnion(ctypes.Union):
    """Union inside the Windows INPUT structure."""

    _fields_ = [
        ("mi", MouseInput),
        ("ki", KeyboardInput),
        ("hi", HardwareInput),
    ]


class Input(ctypes.Structure):
    """ctypes representation of Windows INPUT."""

    _fields_ = [
        ("type", wintypes.DWORD),
        ("union", InputUnion),
    ]


class WindowsInputInjector:
    """Dispatch normalized events to Windows SendInput."""

    def __init__(self) -> None:
        if not hasattr(ctypes, "windll"):
            raise RuntimeError("WindowsInputInjector requires Windows")
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)

    def handle_event(self, event: dict) -> None:
        """Inject one supported input event and ignore unsupported control events."""
        event_type = event["type"]
        if event_type == MOUSE_MOVE:
            self.move_mouse(int(event["x"]), int(event["y"]))
        elif event_type in {MOUSE_DOWN, MOUSE_UP}:
            self.mouse_button(str(event["button"]), pressed=event_type == MOUSE_DOWN)
        elif event_type == MOUSE_WHEEL:
            self.mouse_wheel(int(event["dx"]), int(event["dy"]))
        elif event_type in {KEY_DOWN, KEY_UP}:
            self.key(str(event["key"]), event.get("vk"), pressed=event_type == KEY_DOWN)

    def move_mouse(self, x: int, y: int) -> None:
        """Move the cursor to an absolute position on the primary monitor."""
        width = max(1, int(self._user32.GetSystemMetrics(0)) - 1)
        height = max(1, int(self._user32.GetSystemMetrics(1)) - 1)
        normalized_x = int(x * 65535 / width)
        normalized_y = int(y * 65535 / height)
        self._send_mouse(normalized_x, normalized_y, 0, MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE)

    def mouse_button(self, button: str, *, pressed: bool) -> None:
        """Inject a mouse button transition."""
        flags_by_button = {
            ("left", True): MOUSEEVENTF_LEFTDOWN,
            ("left", False): MOUSEEVENTF_LEFTUP,
            ("right", True): MOUSEEVENTF_RIGHTDOWN,
            ("right", False): MOUSEEVENTF_RIGHTUP,
            ("middle", True): MOUSEEVENTF_MIDDLEDOWN,
            ("middle", False): MOUSEEVENTF_MIDDLEUP,
        }
        flags = flags_by_button.get((button, pressed))
        if flags is not None:
            self._send_mouse(0, 0, 0, flags)

    def mouse_wheel(self, dx: int, dy: int) -> None:
        """Inject vertical and horizontal wheel movement."""
        if dy:
            self._send_mouse(0, 0, dy * WHEEL_DELTA, MOUSEEVENTF_WHEEL)
        if dx:
            self._send_mouse(0, 0, dx * WHEEL_DELTA, MOUSEEVENTF_HWHEEL)

    def key(self, key: str, vk: int | None, *, pressed: bool) -> None:
        """Inject a keyboard transition using virtual-key codes."""
        virtual_key = vk if isinstance(vk, int) else self._key_to_vk(key)
        if virtual_key is None:
            return
        flags = 0 if pressed else KEYEVENTF_KEYUP
        keyboard_input = KeyboardInput(
            wVk=virtual_key,
            wScan=0,
            dwFlags=flags,
            time=0,
            dwExtraInfo=0,
        )
        self._send_input(INPUT_KEYBOARD, InputUnion(ki=keyboard_input))

    def _send_mouse(self, dx: int, dy: int, data: int, flags: int) -> None:
        mouse_input = MouseInput(
            dx=dx,
            dy=dy,
            mouseData=ctypes.c_uint32(data).value,
            dwFlags=flags,
            time=0,
            dwExtraInfo=0,
        )
        self._send_input(INPUT_MOUSE, InputUnion(mi=mouse_input))

    def _send_input(self, input_type: int, union: InputUnion) -> None:
        input_struct = Input(type=input_type, union=union)
        sent = self._user32.SendInput(1, ctypes.byref(input_struct), ctypes.sizeof(input_struct))
        if sent != 1:
            raise OSError(f"SendInput failed with code {ctypes.get_last_error()}")

    def _key_to_vk(self, key: str) -> int | None:
        if len(key) == 1:
            result = self._user32.VkKeyScanW(ord(key))
            if result == -1:
                return None
            return result & 0xFF

        special_keys = {
            "space": 0x20,
            "enter": 0x0D,
            "tab": 0x09,
            "backspace": 0x08,
            "esc": 0x1B,
            "shift": 0x10,
            "shift_l": 0xA0,
            "shift_r": 0xA1,
            "ctrl": 0x11,
            "ctrl_l": 0xA2,
            "ctrl_r": 0xA3,
            "alt": 0x12,
            "alt_l": 0xA4,
            "alt_r": 0xA5,
            "cmd": 0x5B,
            "cmd_l": 0x5B,
            "cmd_r": 0x5C,
            "delete": 0x2E,
            "home": 0x24,
            "end": 0x23,
            "page_up": 0x21,
            "page_down": 0x22,
            "up": 0x26,
            "down": 0x28,
            "left": 0x25,
            "right": 0x27,
        }
        return special_keys.get(key)

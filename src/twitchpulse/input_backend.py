from __future__ import annotations

from typing import Protocol
import ctypes
import sys
import time

from .actions import (
    Action,
    HoldAction,
    KeyAction,
    MouseClickAction,
    SequenceAction,
    WaitAction,
    normalize_key,
)


KEY_TO_VK = {
    **{chr(code).lower(): code for code in range(0x41, 0x5B)},
    **{str(number): 0x30 + number for number in range(10)},
    "space": 0x20,
    "enter": 0x0D,
    "escape": 0x1B,
    "tab": 0x09,
    "shift": 0x10,
    "ctrl": 0x11,
    "alt": 0x12,
    "backspace": 0x08,
    "delete": 0x2E,
    "insert": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
}
KEY_TO_VK.update({f"f{i}": 0x6F + i for i in range(1, 25)})


class InputBackend(Protocol):
    def press_key(self, key: str) -> None:
        ...

    def hold_key(self, key: str, seconds: float) -> None:
        ...

    def click_mouse(self, button: str) -> None:
        ...

    def wait(self, seconds: float) -> None:
        ...


class ActionRunner:
    def __init__(self, backend: InputBackend) -> None:
        self.backend = backend

    def execute(self, actions: tuple[Action, ...], target=None) -> None:
        for action in actions:
            self._execute_one(action)

    def _execute_one(self, action: Action) -> None:
        if isinstance(action, KeyAction):
            self.backend.press_key(action.key)
        elif isinstance(action, HoldAction):
            self.backend.hold_key(action.key, action.seconds)
        elif isinstance(action, MouseClickAction):
            self.backend.click_mouse(action.button)
        elif isinstance(action, WaitAction):
            self.backend.wait(action.seconds)
        elif isinstance(action, SequenceAction):
            for step in action.steps:
                self._execute_one(step)
        else:
            raise TypeError(f"Unsupported action: {action!r}")


class RecordingInputBackend:
    def __init__(self) -> None:
        self.events: list[tuple] = []

    def press_key(self, key: str) -> None:
        self.events.append(("press_key", key))

    def hold_key(self, key: str, seconds: float) -> None:
        self.events.append(("hold_key", key, seconds))

    def click_mouse(self, button: str) -> None:
        self.events.append(("click_mouse", button))

    def wait(self, seconds: float) -> None:
        self.events.append(("wait", seconds))


class DryRunInputBackend(RecordingInputBackend):
    pass


def virtual_key_for_key(key: str) -> int:
    normalized = normalize_key(key)
    try:
        return KEY_TO_VK[normalized]
    except KeyError as exc:
        raise ValueError(f"No virtual-key mapping for {key!r}") from exc


class WinSendInputBackend:
    INPUT_KEYBOARD = 1
    INPUT_MOUSE = 0

    KEYEVENTF_KEYUP = 0x0002
    KEYEVENTF_SCANCODE = 0x0008

    MAPVK_VK_TO_VSC = 0

    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004
    MOUSEEVENTF_RIGHTDOWN = 0x0008
    MOUSEEVENTF_RIGHTUP = 0x0010
    MOUSEEVENTF_MIDDLEDOWN = 0x0020
    MOUSEEVENTF_MIDDLEUP = 0x0040

    _MOUSE_FLAGS = {
        "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
        "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
        "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
    }

    def __init__(self, key_press_seconds: float = 0.03) -> None:
        if sys.platform != "win32":
            raise RuntimeError("WinSendInputBackend is only available on Windows")
        self.key_press_seconds = key_press_seconds
        self.user32 = ctypes.windll.user32

    def press_key(self, key: str) -> None:
        self._key_down(key)
        time.sleep(self.key_press_seconds)
        self._key_up(key)

    def hold_key(self, key: str, seconds: float) -> None:
        self._key_down(key)
        time.sleep(seconds)
        self._key_up(key)

    def click_mouse(self, button: str) -> None:
        flags = self._MOUSE_FLAGS[button]
        self._send_mouse(flags[0])
        self._send_mouse(flags[1])

    def wait(self, seconds: float) -> None:
        time.sleep(seconds)

    def _key_down(self, key: str) -> None:
        self._send_keyboard(key, 0)

    def _key_up(self, key: str) -> None:
        self._send_keyboard(key, self.KEYEVENTF_KEYUP)

    def _send_keyboard(self, key: str, extra_flags: int) -> None:
        vk = virtual_key_for_key(key)
        scan_code = self.user32.MapVirtualKeyW(vk, self.MAPVK_VK_TO_VSC)
        keyboard_input = _KEYBDINPUT(
            wVk=0,
            wScan=scan_code,
            dwFlags=self.KEYEVENTF_SCANCODE | extra_flags,
            time=0,
            dwExtraInfo=0,
        )
        union = _INPUTUNION(ki=keyboard_input)
        self._send_inputs((_INPUT(type=self.INPUT_KEYBOARD, union=union),))

    def _send_mouse(self, flags: int) -> None:
        mouse_input = _MOUSEINPUT(
            dx=0,
            dy=0,
            mouseData=0,
            dwFlags=flags,
            time=0,
            dwExtraInfo=0,
        )
        union = _INPUTUNION(mi=mouse_input)
        self._send_inputs((_INPUT(type=self.INPUT_MOUSE, union=union),))

    def _send_inputs(self, inputs: tuple["_INPUT", ...]) -> None:
        array_type = _INPUT * len(inputs)
        array = array_type(*inputs)
        sent = self.user32.SendInput(len(inputs), array, ctypes.sizeof(_INPUT))
        if sent != len(inputs):
            raise ctypes.WinError()


_ULONG_PTR = ctypes.c_size_t


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", _ULONG_PTR),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", _ULONG_PTR),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [
        ("mi", _MOUSEINPUT),
        ("ki", _KEYBDINPUT),
    ]


class _INPUT(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_ulong),
        ("union", _INPUTUNION),
    ]

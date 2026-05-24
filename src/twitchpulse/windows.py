from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Protocol
import ctypes
import re
import sys

from .config import ProfileConfig


@dataclass(frozen=True)
class WindowTarget:
    hwnd: int
    title: str
    process_name: str = ""


class WindowDiscovery(Protocol):
    def list_windows(self) -> tuple[WindowTarget, ...]:
        ...

    def focus(self, target: WindowTarget) -> bool:
        ...


class StaticWindowDiscovery:
    def __init__(self, windows: Iterable[WindowTarget]) -> None:
        self.windows = tuple(windows)
        self.focused: list[WindowTarget] = []

    def list_windows(self) -> tuple[WindowTarget, ...]:
        return self.windows

    def focus(self, target: WindowTarget) -> bool:
        self.focused.append(target)
        return True


class WindowsTargetResolver:
    def __init__(self, discovery: WindowDiscovery | None = None) -> None:
        self.discovery = discovery or WinApiWindowDiscovery()

    def resolve(self, profile: ProfileConfig) -> WindowTarget | None:
        return find_matching_window(profile, self.discovery.list_windows())

    def focus(self, target: WindowTarget) -> bool:
        return self.discovery.focus(target)


def find_matching_window(
    profile: ProfileConfig,
    windows: Iterable[WindowTarget],
) -> WindowTarget | None:
    window_list = tuple(windows)
    process_names = {process.lower() for process in profile.processes}
    for window in window_list:
        if window.process_name.lower() in process_names:
            return window

    patterns = [re.compile(pattern, re.IGNORECASE) for pattern in profile.title_patterns]
    for window in window_list:
        if any(pattern.search(window.title) for pattern in patterns):
            return window

    return None


class WinApiWindowDiscovery:
    SW_RESTORE = 9

    def __init__(self) -> None:
        if sys.platform == "win32":
            self.user32 = ctypes.windll.user32
        else:
            self.user32 = None

    def list_windows(self) -> tuple[WindowTarget, ...]:
        if self.user32 is None:
            return ()

        windows: list[WindowTarget] = []
        enum_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def callback(hwnd, lparam):
            if not self.user32.IsWindowVisible(hwnd):
                return True
            length = self.user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            self.user32.GetWindowTextW(hwnd, buffer, length + 1)
            title = buffer.value
            if title:
                pid = ctypes.c_ulong()
                self.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                windows.append(
                    WindowTarget(
                        hwnd=int(hwnd),
                        title=title,
                        process_name=_process_name(pid.value),
                    )
                )
            return True

        self.user32.EnumWindows(enum_proc(callback), 0)
        return tuple(windows)

    def focus(self, target: WindowTarget) -> bool:
        if self.user32 is None:
            return False
        self.user32.ShowWindow(target.hwnd, self.SW_RESTORE)
        return bool(self.user32.SetForegroundWindow(target.hwnd))


def _process_name(pid: int) -> str:
    try:
        import psutil  # type: ignore

        return psutil.Process(pid).name()
    except Exception:
        return ""


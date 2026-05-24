import unittest

import _path  # noqa: F401

from twitchpulse.config import ProfileConfig
from twitchpulse.windows import (
    StaticWindowDiscovery,
    WindowTarget,
    WindowsTargetResolver,
    find_matching_window,
)


class WindowsTargetingTests(unittest.TestCase):
    def test_process_match_is_case_insensitive(self):
        profile = ProfileConfig(
            name="Roblox",
            processes=("RobloxPlayerBeta.exe",),
            title_patterns=(),
            rewards={},
        )
        windows = [
            WindowTarget(hwnd=1, title="Notepad", process_name="notepad.exe"),
            WindowTarget(hwnd=2, title="Roblox", process_name="robloxplayerbeta.exe"),
        ]

        self.assertEqual(find_matching_window(profile, windows), windows[1])

    def test_title_pattern_match_is_used_when_process_does_not_match(self):
        profile = ProfileConfig(
            name="Studio",
            processes=("missing.exe",),
            title_patterns=(".*Roblox.*",),
            rewards={},
        )
        windows = [
            WindowTarget(hwnd=3, title="Roblox - Game", process_name="unknown.exe"),
        ]

        self.assertEqual(find_matching_window(profile, windows), windows[0])

    def test_resolver_focus_delegates_to_discovery(self):
        target = WindowTarget(hwnd=4, title="Roblox", process_name="RobloxPlayerBeta.exe")
        discovery = StaticWindowDiscovery([target])
        resolver = WindowsTargetResolver(discovery)
        profile = ProfileConfig(
            name="Roblox",
            processes=("RobloxPlayerBeta.exe",),
            title_patterns=(),
            rewards={},
        )

        self.assertEqual(resolver.resolve(profile), target)
        self.assertTrue(resolver.focus(target))
        self.assertEqual(discovery.focused, [target])


if __name__ == "__main__":
    unittest.main()


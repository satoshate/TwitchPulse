import unittest

import _path  # noqa: F401

from twitchpulse.actions import HoldAction, KeyAction
from twitchpulse.config import load_config_from_dict


class ConfigTests(unittest.TestCase):
    def test_new_config_defaults_to_fail_closed_targeting(self):
        cfg = load_config_from_dict(
            {
                "version": 1,
                "twitch": {
                    "channel_login": "misokuta_yuki",
                    "client_id": "client-1",
                },
                "profiles": [
                    {
                        "name": "Roblox",
                        "processes": ["RobloxPlayerBeta.exe"],
                        "title_patterns": ["Roblox"],
                        "rewards": {"Jump": "space"},
                    }
                ],
            }
        )

        self.assertFalse(cfg.targeting.allow_active_window_fallback)
        self.assertEqual(cfg.profiles[0].name, "Roblox")
        self.assertEqual(cfg.profiles[0].processes, ("RobloxPlayerBeta.exe",))
        self.assertEqual(cfg.profiles[0].rewards["jump"], (KeyAction(key="space"),))

    def test_legacy_config_is_migrated_with_hold_key_semantics(self):
        cfg = load_config_from_dict(
            {
                "twitch_channel_name": "Misokuta_Yuki",
                "twitch_client_id": "client-1",
                "twitch_oauth_token": "oauth:legacy-token",
                "rewards": {
                    "Move Forward": "w",
                    "Jump": "space",
                },
                "key_behavior": {
                    "hold_duration_seconds": 0.75,
                    "hold_keys": ["w", "a", "s", "d"],
                    "single_press_keys": ["space", "e"],
                },
            }
        )

        self.assertEqual(cfg.version, 1)
        self.assertEqual(cfg.twitch.channel_login, "misokuta_yuki")
        self.assertEqual(cfg.twitch.client_id, "client-1")
        self.assertEqual(cfg.twitch.access_token, "legacy-token")
        self.assertEqual(
            cfg.profiles[0].rewards["move forward"],
            (HoldAction(key="w", seconds=0.75),),
        )
        self.assertEqual(cfg.profiles[0].rewards["jump"], (KeyAction(key="space"),))

    def test_config_rejects_empty_profile_list(self):
        with self.assertRaises(ValueError):
            load_config_from_dict(
                {
                    "version": 1,
                    "twitch": {
                        "channel_login": "streamer",
                        "client_id": "client-1",
                    },
                    "profiles": [],
                }
            )


if __name__ == "__main__":
    unittest.main()


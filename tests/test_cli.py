import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import _path  # noqa: F401

from twitchpulse.cli import run_cli
from twitchpulse.config import load_config


class CliTests(unittest.TestCase):
    def test_init_writes_valid_config_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.json"

            with redirect_stdout(io.StringIO()):
                exit_code = run_cli(["init", "--config", str(config_path)])

            self.assertEqual(exit_code, 0)
            cfg = load_config(config_path)
            self.assertEqual(cfg.twitch.channel_login, "your_channel_login")
            self.assertFalse(cfg.targeting.allow_active_window_fallback)

    def test_validate_accepts_structurally_valid_config_without_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.json"
            config_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "twitch": {
                            "channel_login": "streamer",
                            "client_id": "client-1",
                        },
                        "profiles": [
                            {
                                "name": "Roblox",
                                "processes": ["RobloxPlayerBeta.exe"],
                                "rewards": {"Jump": "space"},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            output = io.StringIO()

            with redirect_stdout(output):
                exit_code = run_cli(["validate", "--config", str(config_path)])

            self.assertEqual(exit_code, 0)
            self.assertIn("Config OK", output.getvalue())
            self.assertIn("No access token configured", output.getvalue())


if __name__ == "__main__":
    unittest.main()

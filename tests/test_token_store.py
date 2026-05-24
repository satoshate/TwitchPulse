import tempfile
import unittest
from pathlib import Path

import _path  # noqa: F401

from twitchpulse.config import load_config_from_dict
from twitchpulse.token_store import StoredTokens, load_stored_tokens, resolve_tokens, save_stored_tokens


class TokenStoreTests(unittest.TestCase):
    def test_token_file_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            token_path = Path(tmp) / "tokens.json"
            tokens = StoredTokens(
                access_token="access-1",
                refresh_token="refresh-1",
                scopes=("channel:read:redemptions",),
                expires_in=3600,
                token_type="bearer",
            )

            save_stored_tokens(token_path, tokens)

            self.assertEqual(load_stored_tokens(token_path), tokens)

    def test_resolve_tokens_prefers_config_access_token_over_file_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            token_path = Path(tmp) / "tokens.json"
            save_stored_tokens(
                token_path,
                StoredTokens(
                    access_token="file-access",
                    refresh_token="file-refresh",
                    scopes=("channel:read:redemptions",),
                    expires_in=3600,
                ),
            )
            cfg = load_config_from_dict(
                {
                    "version": 1,
                    "twitch": {
                        "channel_login": "streamer",
                        "client_id": "client-1",
                        "access_token": "config-access",
                        "token_path": str(token_path),
                    },
                    "profiles": [
                        {
                            "name": "Default",
                            "rewards": {"Jump": "space"},
                        }
                    ],
                }
            )

            resolved = resolve_tokens(cfg)

            self.assertEqual(resolved.access_token, "config-access")
            self.assertEqual(resolved.refresh_token, "file-refresh")


if __name__ == "__main__":
    unittest.main()


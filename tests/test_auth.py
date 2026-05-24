import unittest

import _path  # noqa: F401

from twitchpulse.twitch.auth import (
    REQUIRED_REDEMPTION_SCOPES,
    TokenValidation,
    build_refresh_token_request,
    missing_required_scopes,
    normalize_access_token,
)


class AuthTests(unittest.TestCase):
    def test_normalize_access_token_removes_legacy_oauth_prefix(self):
        self.assertEqual(normalize_access_token("oauth:abc123"), "abc123")
        self.assertEqual(normalize_access_token("Bearer abc123"), "abc123")
        self.assertEqual(normalize_access_token(" abc123 "), "abc123")

    def test_validation_response_reports_missing_required_scopes(self):
        validation = TokenValidation.from_payload(
            {
                "client_id": "client-1",
                "login": "streamer",
                "user_id": "42",
                "scopes": ["chat:read"],
                "expires_in": 3600,
            }
        )

        self.assertEqual(
            missing_required_scopes(validation.scopes, REQUIRED_REDEMPTION_SCOPES),
            ("channel:read:redemptions",),
        )

    def test_manage_redemptions_scope_satisfies_read_requirement(self):
        validation = TokenValidation.from_payload(
            {
                "client_id": "client-1",
                "login": "streamer",
                "user_id": "42",
                "scopes": ["channel:manage:redemptions"],
                "expires_in": 3600,
            }
        )

        self.assertEqual(
            missing_required_scopes(validation.scopes, REQUIRED_REDEMPTION_SCOPES),
            (),
        )

    def test_public_refresh_request_omits_client_secret(self):
        data = build_refresh_token_request(
            client_id="client-1",
            refresh_token="refresh-1",
            client_secret=None,
        )

        self.assertEqual(data["grant_type"], "refresh_token")
        self.assertEqual(data["client_id"], "client-1")
        self.assertEqual(data["refresh_token"], "refresh-1")
        self.assertNotIn("client_secret", data)

    def test_confidential_refresh_request_includes_client_secret(self):
        data = build_refresh_token_request(
            client_id="client-1",
            refresh_token="refresh-1",
            client_secret="secret-1",
        )

        self.assertEqual(data["client_secret"], "secret-1")


if __name__ == "__main__":
    unittest.main()


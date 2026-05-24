import unittest

import _path  # noqa: F401

from twitchpulse.twitch.eventsub import (
    KeepaliveMessage,
    NotificationMessage,
    ReconnectMessage,
    RevocationMessage,
    WelcomeMessage,
    build_redemption_subscription_payload,
    classify_eventsub_message,
)


class EventSubMessageTests(unittest.TestCase):
    def test_welcome_message_extracts_session_and_keepalive_timeout(self):
        message = classify_eventsub_message(
            {
                "metadata": {
                    "message_id": "msg-1",
                    "message_type": "session_welcome",
                },
                "payload": {
                    "session": {
                        "id": "session-1",
                        "keepalive_timeout_seconds": 30,
                    }
                },
            }
        )

        self.assertEqual(
            message,
            WelcomeMessage(
                message_id="msg-1",
                session_id="session-1",
                keepalive_timeout_seconds=30,
                reconnect_url=None,
            ),
        )

    def test_keepalive_message_is_classified(self):
        message = classify_eventsub_message(
            {
                "metadata": {
                    "message_id": "msg-2",
                    "message_type": "session_keepalive",
                },
                "payload": {},
            }
        )

        self.assertEqual(message, KeepaliveMessage(message_id="msg-2"))

    def test_notification_message_extracts_redemption_event(self):
        message = classify_eventsub_message(
            {
                "metadata": {
                    "message_id": "msg-3",
                    "message_type": "notification",
                },
                "payload": {
                    "event": {
                        "id": "redemption-1",
                        "user_name": "Viewer",
                        "reward": {"title": "Jump"},
                    }
                },
            }
        )

        self.assertEqual(
            message,
            NotificationMessage(
                message_id="msg-3",
                event_id="redemption-1",
                reward_title="Jump",
                user_name="Viewer",
                raw_event={
                    "id": "redemption-1",
                    "user_name": "Viewer",
                    "reward": {"title": "Jump"},
                },
            ),
        )

    def test_reconnect_message_uses_reconnect_url_verbatim(self):
        message = classify_eventsub_message(
            {
                "metadata": {
                    "message_id": "msg-4",
                    "message_type": "session_reconnect",
                },
                "payload": {
                    "session": {
                        "reconnect_url": "wss://eventsub.wss.twitch.tv/ws?session=next",
                    }
                },
            }
        )

        self.assertEqual(
            message,
            ReconnectMessage(
                message_id="msg-4",
                reconnect_url="wss://eventsub.wss.twitch.tv/ws?session=next",
            ),
        )

    def test_revocation_message_surfaces_reason(self):
        message = classify_eventsub_message(
            {
                "metadata": {
                    "message_id": "msg-5",
                    "message_type": "revocation",
                },
                "payload": {
                    "subscription": {
                        "status": "authorization_revoked",
                        "type": "channel.channel_points_custom_reward_redemption.add",
                    }
                },
            }
        )

        self.assertEqual(
            message,
            RevocationMessage(
                message_id="msg-5",
                status="authorization_revoked",
                subscription_type="channel.channel_points_custom_reward_redemption.add",
            ),
        )

    def test_redemption_subscription_payload_uses_websocket_transport(self):
        payload = build_redemption_subscription_payload(
            broadcaster_user_id="42",
            session_id="session-1",
        )

        self.assertEqual(
            payload,
            {
                "type": "channel.channel_points_custom_reward_redemption.add",
                "version": "1",
                "condition": {"broadcaster_user_id": "42"},
                "transport": {"method": "websocket", "session_id": "session-1"},
            },
        )


if __name__ == "__main__":
    unittest.main()


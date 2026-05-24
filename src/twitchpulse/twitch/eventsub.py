from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, TypeAlias
import asyncio
import json
import logging


REDEMPTION_SUBSCRIPTION_TYPE = "channel.channel_points_custom_reward_redemption.add"
REDEMPTION_SUBSCRIPTION_VERSION = "1"


@dataclass(frozen=True)
class WelcomeMessage:
    message_id: str
    session_id: str
    keepalive_timeout_seconds: int
    reconnect_url: str | None


@dataclass(frozen=True)
class KeepaliveMessage:
    message_id: str


@dataclass(frozen=True)
class NotificationMessage:
    message_id: str
    event_id: str
    reward_title: str
    user_name: str
    raw_event: Mapping[str, Any]


@dataclass(frozen=True)
class ReconnectMessage:
    message_id: str
    reconnect_url: str


@dataclass(frozen=True)
class RevocationMessage:
    message_id: str
    status: str
    subscription_type: str


EventSubMessage: TypeAlias = (
    WelcomeMessage
    | KeepaliveMessage
    | NotificationMessage
    | ReconnectMessage
    | RevocationMessage
)


class EventSubError(RuntimeError):
    pass


def classify_eventsub_message(payload: Mapping[str, Any]) -> EventSubMessage:
    metadata = _mapping(payload.get("metadata"))
    body = _mapping(payload.get("payload"))
    message_id = str(metadata.get("message_id", ""))
    message_type = str(metadata.get("message_type", ""))

    if message_type == "session_welcome":
        session = _mapping(body.get("session"))
        return WelcomeMessage(
            message_id=message_id,
            session_id=str(session.get("id", "")),
            keepalive_timeout_seconds=int(session.get("keepalive_timeout_seconds", 10)),
            reconnect_url=_optional_string(session.get("reconnect_url")),
        )

    if message_type == "session_keepalive":
        return KeepaliveMessage(message_id=message_id)

    if message_type == "notification":
        event = _mapping(body.get("event"))
        reward = _mapping(event.get("reward"))
        return NotificationMessage(
            message_id=message_id,
            event_id=str(event.get("id", message_id)),
            reward_title=str(reward.get("title", "")),
            user_name=str(event.get("user_name", "")),
            raw_event=event,
        )

    if message_type == "session_reconnect":
        session = _mapping(body.get("session"))
        reconnect_url = str(session.get("reconnect_url", ""))
        return ReconnectMessage(message_id=message_id, reconnect_url=reconnect_url)

    if message_type == "revocation":
        subscription = _mapping(body.get("subscription"))
        return RevocationMessage(
            message_id=message_id,
            status=str(subscription.get("status", "")),
            subscription_type=str(subscription.get("type", "")),
        )

    raise ValueError(f"Unsupported EventSub message type: {message_type!r}")


def build_redemption_subscription_payload(
    broadcaster_user_id: str,
    session_id: str,
    reward_id: str | None = None,
) -> dict[str, Any]:
    condition = {"broadcaster_user_id": broadcaster_user_id}
    if reward_id:
        condition["reward_id"] = reward_id
    return {
        "type": REDEMPTION_SUBSCRIPTION_TYPE,
        "version": REDEMPTION_SUBSCRIPTION_VERSION,
        "condition": condition,
        "transport": {"method": "websocket", "session_id": session_id},
    }


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _optional_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text or None


class EventSubClient:
    def __init__(
        self,
        http_session,
        client_id: str,
        access_token: str,
        channel_login: str,
        dispatcher,
        logger: logging.Logger | None = None,
    ) -> None:
        self.http_session = http_session
        self.client_id = client_id
        self.access_token = access_token
        self.channel_login = channel_login
        self.dispatcher = dispatcher
        self.logger = logger or logging.getLogger(__name__)
        self.broadcaster_user_id: str | None = None

    @property
    def headers(self) -> dict[str, str]:
        return {
            "Client-ID": self.client_id,
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    async def resolve_broadcaster_user_id(self) -> str:
        if self.broadcaster_user_id:
            return self.broadcaster_user_id
        url = f"https://api.twitch.tv/helix/users?login={self.channel_login}"
        async with self.http_session.get(url, headers=self.headers, timeout=15) as response:
            payload = await response.json(content_type=None)
            if response.status != 200:
                raise EventSubError(f"Get users failed: HTTP {response.status}: {payload}")
            data = payload.get("data", [])
            if not data:
                raise EventSubError(f"Twitch channel not found: {self.channel_login}")
            self.broadcaster_user_id = str(data[0]["id"])
            return self.broadcaster_user_id

    async def create_redemption_subscription(self, session_id: str) -> None:
        broadcaster_user_id = await self.resolve_broadcaster_user_id()
        payload = build_redemption_subscription_payload(broadcaster_user_id, session_id)
        async with self.http_session.post(
            "https://api.twitch.tv/helix/eventsub/subscriptions",
            headers=self.headers,
            json=payload,
            timeout=15,
        ) as response:
            response_payload = await response.json(content_type=None)
            if response.status != 202:
                raise EventSubError(
                    "Create EventSub subscription failed: "
                    f"HTTP {response.status}: {response_payload}"
                )

    async def listen_forever(self, stop_event: asyncio.Event | None = None) -> None:
        import websockets

        url = "wss://eventsub.wss.twitch.tv/ws?keepalive_timeout_seconds=30"
        reconnect_delay = 1.0
        while stop_event is None or not stop_event.is_set():
            try:
                next_url = await self._listen_once(websockets, url, stop_event)
                url = next_url or "wss://eventsub.wss.twitch.tv/ws?keepalive_timeout_seconds=30"
                reconnect_delay = 1.0
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.logger.warning(
                    "EventSub connection failed: %s. Reconnecting in %.1fs",
                    exc,
                    reconnect_delay,
                )
                await asyncio.sleep(reconnect_delay)
                reconnect_delay = min(reconnect_delay * 2, 60.0)

    async def _listen_once(self, websockets_module, url: str, stop_event) -> str | None:
        keepalive_timeout = 30
        async with websockets_module.connect(
            url,
            ping_interval=20,
            ping_timeout=20,
            close_timeout=5,
        ) as websocket:
            while stop_event is None or not stop_event.is_set():
                raw = await asyncio.wait_for(
                    websocket.recv(),
                    timeout=keepalive_timeout + 5,
                )
                message = classify_eventsub_message(json.loads(raw))
                if isinstance(message, WelcomeMessage):
                    keepalive_timeout = message.keepalive_timeout_seconds
                    await self.create_redemption_subscription(message.session_id)
                    self.logger.info("EventSub session ready: %s", message.session_id)
                elif isinstance(message, KeepaliveMessage):
                    self.logger.debug("EventSub keepalive: %s", message.message_id)
                elif isinstance(message, NotificationMessage):
                    from ..dispatch import RedemptionEvent

                    self.dispatcher.handle_redemption(
                        RedemptionEvent(
                            message_id=message.message_id,
                            event_id=message.event_id,
                            reward_title=message.reward_title,
                            user_name=message.user_name,
                        )
                    )
                elif isinstance(message, ReconnectMessage):
                    self.logger.info("EventSub reconnect requested")
                    return message.reconnect_url
                elif isinstance(message, RevocationMessage):
                    raise EventSubError(
                        f"EventSub subscription revoked: {message.status} "
                        f"({message.subscription_type})"
                    )
        return None

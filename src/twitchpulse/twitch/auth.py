from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Any
import asyncio


REQUIRED_REDEMPTION_SCOPES = ("channel:read:redemptions",)
REDEMPTION_SCOPE_ALTERNATIVES = {
    "channel:read:redemptions": ("channel:manage:redemptions",),
}


@dataclass(frozen=True)
class TokenValidation:
    client_id: str
    login: str
    user_id: str
    scopes: tuple[str, ...]
    expires_in: int

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> "TokenValidation":
        return cls(
            client_id=str(payload.get("client_id", "")),
            login=str(payload.get("login", "")),
            user_id=str(payload.get("user_id", "")),
            scopes=tuple(str(scope) for scope in payload.get("scopes", ())),
            expires_in=int(payload.get("expires_in", 0)),
        )


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str | None
    scopes: tuple[str, ...]
    expires_in: int
    token_type: str = "bearer"

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> "TokenPair":
        return cls(
            access_token=normalize_access_token(str(payload.get("access_token", ""))),
            refresh_token=(
                str(payload.get("refresh_token"))
                if payload.get("refresh_token") is not None
                else None
            ),
            scopes=tuple(str(scope) for scope in payload.get("scope", payload.get("scopes", ()))),
            expires_in=int(payload.get("expires_in", 0)),
            token_type=str(payload.get("token_type", "bearer")),
        )


@dataclass(frozen=True)
class DeviceCodeResponse:
    device_code: str
    user_code: str
    verification_uri: str
    expires_in: int
    interval: int

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> "DeviceCodeResponse":
        return cls(
            device_code=str(payload.get("device_code", "")),
            user_code=str(payload.get("user_code", "")),
            verification_uri=str(payload.get("verification_uri", "")),
            expires_in=int(payload.get("expires_in", 0)),
            interval=int(payload.get("interval", 5)),
        )


class AuthError(RuntimeError):
    pass


def normalize_access_token(token: str) -> str:
    normalized = str(token).strip()
    if normalized.lower().startswith("oauth:"):
        normalized = normalized.split(":", 1)[1].strip()
    if normalized.lower().startswith("bearer "):
        normalized = normalized.split(None, 1)[1].strip()
    return normalized


def missing_required_scopes(
    granted_scopes: Iterable[str],
    required_scopes: Iterable[str],
) -> tuple[str, ...]:
    granted = set(granted_scopes)
    missing: list[str] = []
    for required in required_scopes:
        alternatives = REDEMPTION_SCOPE_ALTERNATIVES.get(required, ())
        if required not in granted and not any(alt in granted for alt in alternatives):
            missing.append(required)
    return tuple(missing)


def build_refresh_token_request(
    client_id: str,
    refresh_token: str,
    client_secret: str | None,
) -> dict[str, str]:
    data = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id,
    }
    if client_secret:
        data["client_secret"] = client_secret
    return data


async def validate_access_token(http_session, access_token: str) -> TokenValidation:
    headers = {"Authorization": f"Bearer {normalize_access_token(access_token)}"}
    async with http_session.get(
        "https://id.twitch.tv/oauth2/validate",
        headers=headers,
        timeout=15,
    ) as response:
        payload = await response.json(content_type=None)
        if response.status != 200:
            raise AuthError(f"Token validation failed: HTTP {response.status}: {payload}")
        return TokenValidation.from_payload(payload)


async def refresh_access_token(
    http_session,
    client_id: str,
    refresh_token: str,
    client_secret: str | None = None,
) -> TokenPair:
    data = build_refresh_token_request(client_id, refresh_token, client_secret)
    async with http_session.post(
        "https://id.twitch.tv/oauth2/token",
        data=data,
        timeout=20,
    ) as response:
        payload = await response.json(content_type=None)
        if response.status != 200:
            raise AuthError(f"Token refresh failed: HTTP {response.status}: {payload}")
        return TokenPair.from_payload(payload)


async def start_device_code_flow(
    http_session,
    client_id: str,
    scopes: Iterable[str] = REQUIRED_REDEMPTION_SCOPES,
) -> DeviceCodeResponse:
    async with http_session.post(
        "https://id.twitch.tv/oauth2/device",
        data={"client_id": client_id, "scopes": " ".join(scopes)},
        timeout=20,
    ) as response:
        payload = await response.json(content_type=None)
        if response.status != 200:
            raise AuthError(f"Device code request failed: HTTP {response.status}: {payload}")
        return DeviceCodeResponse.from_payload(payload)


async def poll_device_code_flow(
    http_session,
    client_id: str,
    device_code: str,
    scopes: Iterable[str] = REQUIRED_REDEMPTION_SCOPES,
    interval: int = 5,
    expires_in: int = 1800,
) -> TokenPair:
    deadline = asyncio.get_running_loop().time() + expires_in
    data = {
        "client_id": client_id,
        "scopes": " ".join(scopes),
        "device_code": device_code,
        "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
    }

    while asyncio.get_running_loop().time() < deadline:
        async with http_session.post(
            "https://id.twitch.tv/oauth2/token",
            data=data,
            timeout=20,
        ) as response:
            payload = await response.json(content_type=None)
            if response.status == 200:
                return TokenPair.from_payload(payload)
            message = str(payload.get("message", "")).lower()
            if "authorization_pending" not in message:
                raise AuthError(f"Device token request failed: HTTP {response.status}: {payload}")
        await asyncio.sleep(interval)

    raise AuthError("Device authorization timed out")

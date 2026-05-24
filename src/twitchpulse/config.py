from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping
import json

from .actions import Action, HoldAction, parse_action_list
from .twitch.auth import normalize_access_token


DEFAULT_SCOPES = ("channel:read:redemptions",)


@dataclass(frozen=True)
class TwitchConfig:
    channel_login: str
    client_id: str
    client_secret: str | None = None
    access_token: str | None = None
    refresh_token: str | None = None
    token_path: str = ".twitchpulse_tokens.json"
    scopes: tuple[str, ...] = DEFAULT_SCOPES


@dataclass(frozen=True)
class RuntimeConfig:
    dry_run: bool = False
    log_level: str = "INFO"
    duplicate_ttl_seconds: float = 600.0


@dataclass(frozen=True)
class TargetingConfig:
    allow_active_window_fallback: bool = False


@dataclass(frozen=True)
class ProfileConfig:
    name: str
    processes: tuple[str, ...] = ()
    title_patterns: tuple[str, ...] = ()
    rewards: dict[str, tuple[Action, ...]] = field(default_factory=dict)
    rate_limit_seconds: float = 1.0
    focus_before_input: bool = True


@dataclass(frozen=True)
class AppConfig:
    version: int
    twitch: TwitchConfig
    profiles: tuple[ProfileConfig, ...]
    targeting: TargetingConfig = field(default_factory=TargetingConfig)
    runtime: RuntimeConfig = field(default_factory=RuntimeConfig)


def normalize_reward_title(title: str) -> str:
    return " ".join(str(title).strip().lower().split())


def load_config(path: str | Path) -> AppConfig:
    with Path(path).open("r", encoding="utf-8") as file:
        return load_config_from_dict(json.load(file))


def load_config_from_dict(raw: Mapping[str, Any]) -> AppConfig:
    if _looks_like_legacy_config(raw):
        return _load_legacy_config(raw)
    return _load_v1_config(raw)


def _looks_like_legacy_config(raw: Mapping[str, Any]) -> bool:
    return "twitch_channel_name" in raw or "twitch_oauth_token" in raw


def _load_v1_config(raw: Mapping[str, Any]) -> AppConfig:
    twitch_raw = _require_mapping(raw, "twitch")
    profiles_raw = raw.get("profiles")
    if not isinstance(profiles_raw, list) or not profiles_raw:
        raise ValueError("Config requires at least one profile")

    twitch = TwitchConfig(
        channel_login=_require_string(twitch_raw, "channel_login").lower(),
        client_id=_require_string(twitch_raw, "client_id"),
        client_secret=_optional_string(twitch_raw, "client_secret"),
        access_token=_optional_token(twitch_raw, "access_token"),
        refresh_token=_optional_string(twitch_raw, "refresh_token"),
        token_path=str(twitch_raw.get("token_path", ".twitchpulse_tokens.json")),
        scopes=tuple(twitch_raw.get("scopes", DEFAULT_SCOPES)),
    )

    targeting_raw = raw.get("targeting", {})
    if targeting_raw is None:
        targeting_raw = {}
    if not isinstance(targeting_raw, Mapping):
        raise ValueError("targeting must be an object")
    targeting = TargetingConfig(
        allow_active_window_fallback=bool(
            targeting_raw.get("allow_active_window_fallback", False)
        )
    )

    runtime_raw = raw.get("runtime", {})
    if runtime_raw is None:
        runtime_raw = {}
    if not isinstance(runtime_raw, Mapping):
        raise ValueError("runtime must be an object")
    runtime = RuntimeConfig(
        dry_run=bool(runtime_raw.get("dry_run", False)),
        log_level=str(runtime_raw.get("log_level", "INFO")).upper(),
        duplicate_ttl_seconds=float(runtime_raw.get("duplicate_ttl_seconds", 600.0)),
    )

    profiles = tuple(_load_profile(profile_raw) for profile_raw in profiles_raw)
    return AppConfig(
        version=int(raw.get("version", 1)),
        twitch=twitch,
        profiles=profiles,
        targeting=targeting,
        runtime=runtime,
    )


def _load_legacy_config(raw: Mapping[str, Any]) -> AppConfig:
    key_behavior = raw.get("key_behavior", {})
    if not isinstance(key_behavior, Mapping):
        key_behavior = {}
    hold_keys = {
        str(key).strip().lower()
        for key in key_behavior.get("hold_keys", ("w", "a", "s", "d"))
    }
    hold_seconds = float(key_behavior.get("hold_duration_seconds", 1.0))

    rewards: dict[str, tuple[Action, ...]] = {}
    rewards_raw = raw.get("rewards", {})
    if isinstance(rewards_raw, Mapping):
        for title, key in rewards_raw.items():
            key_name = str(key).strip().lower()
            if key_name in hold_keys:
                rewards[normalize_reward_title(str(title))] = (
                    HoldAction(key=key_name, seconds=hold_seconds),
                )
            else:
                rewards[normalize_reward_title(str(title))] = parse_action_list(key_name)

    profile = ProfileConfig(
        name="Default",
        processes=("RobloxPlayerBeta.exe", "cs2.exe", "dota2.exe"),
        title_patterns=(),
        rewards=rewards,
        rate_limit_seconds=1.0,
        focus_before_input=True,
    )
    return AppConfig(
        version=1,
        twitch=TwitchConfig(
            channel_login=str(raw.get("twitch_channel_name", "")).strip().lower(),
            client_id=str(raw.get("twitch_client_id", "")).strip(),
            access_token=_optional_token(raw, "twitch_oauth_token"),
        ),
        profiles=(profile,),
        targeting=TargetingConfig(allow_active_window_fallback=False),
        runtime=RuntimeConfig(),
    )


def _load_profile(raw: Mapping[str, Any]) -> ProfileConfig:
    if not isinstance(raw, Mapping):
        raise ValueError("profile must be an object")
    rewards_raw = raw.get("rewards", {})
    if not isinstance(rewards_raw, Mapping):
        raise ValueError("profile rewards must be an object")
    rewards = {
        normalize_reward_title(str(title)): parse_action_list(spec)
        for title, spec in rewards_raw.items()
    }
    return ProfileConfig(
        name=_require_string(raw, "name"),
        processes=tuple(str(item) for item in raw.get("processes", ())),
        title_patterns=tuple(str(item) for item in raw.get("title_patterns", ())),
        rewards=rewards,
        rate_limit_seconds=float(raw.get("rate_limit_seconds", 1.0)),
        focus_before_input=bool(raw.get("focus_before_input", True)),
    )


def _require_mapping(raw: Mapping[str, Any], field_name: str) -> Mapping[str, Any]:
    value = raw.get(field_name)
    if not isinstance(value, Mapping):
        raise ValueError(f"{field_name} must be an object")
    return value


def _require_string(raw: Mapping[str, Any], field_name: str) -> str:
    value = str(raw.get(field_name, "")).strip()
    if not value:
        raise ValueError(f"{field_name} is required")
    return value


def _optional_string(raw: Mapping[str, Any], field_name: str) -> str | None:
    value = raw.get(field_name)
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None


def _optional_token(raw: Mapping[str, Any], field_name: str) -> str | None:
    value = _optional_string(raw, field_name)
    return normalize_access_token(value) if value else None


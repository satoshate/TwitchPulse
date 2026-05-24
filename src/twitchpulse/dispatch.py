from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
import time

from .actions import Action
from .config import AppConfig, ProfileConfig, normalize_reward_title


@dataclass(frozen=True)
class RedemptionEvent:
    message_id: str
    reward_title: str
    user_name: str
    event_id: str | None = None


@dataclass(frozen=True)
class DispatchResult:
    executed: bool
    reason: str
    profile_name: str | None = None
    reward_title: str | None = None


class Clock(Protocol):
    def monotonic(self) -> float:
        ...


class MonotonicClock:
    def monotonic(self) -> float:
        return time.monotonic()


class TargetResolver(Protocol):
    def resolve(self, profile: ProfileConfig):
        ...

    def focus(self, target) -> bool:
        ...


class ActionExecutor(Protocol):
    def execute(self, actions: tuple[Action, ...], target) -> None:
        ...


class Dispatcher:
    def __init__(
        self,
        config: AppConfig,
        targets: TargetResolver,
        executor: ActionExecutor,
        clock: Clock | None = None,
    ) -> None:
        self.config = config
        self.targets = targets
        self.executor = executor
        self.clock = clock or MonotonicClock()
        self._seen_message_ids: dict[str, float] = {}
        self._last_triggered: dict[tuple[str, str], float] = {}

    def handle_redemption(self, event: RedemptionEvent) -> DispatchResult:
        now = self.clock.monotonic()
        self._prune_seen(now)
        if event.message_id in self._seen_message_ids:
            return DispatchResult(False, "duplicate_event", reward_title=event.reward_title)
        self._seen_message_ids[event.message_id] = now

        reward_key = normalize_reward_title(event.reward_title)
        match = self._find_reward(reward_key)
        if match is None:
            return DispatchResult(False, "reward_not_configured", reward_title=event.reward_title)

        profile, actions = match
        rate_key = (profile.name.lower(), reward_key)
        last_triggered = self._last_triggered.get(rate_key)
        if (
            last_triggered is not None
            and now - last_triggered < profile.rate_limit_seconds
        ):
            return DispatchResult(
                False,
                "rate_limited",
                profile_name=profile.name,
                reward_title=event.reward_title,
            )

        target = self.targets.resolve(profile)
        if target is None and not self.config.targeting.allow_active_window_fallback:
            return DispatchResult(
                False,
                "target_not_found",
                profile_name=profile.name,
                reward_title=event.reward_title,
            )

        if target is not None and profile.focus_before_input:
            if not self.targets.focus(target):
                return DispatchResult(
                    False,
                    "focus_failed",
                    profile_name=profile.name,
                    reward_title=event.reward_title,
                )

        self.executor.execute(actions, target)
        self._last_triggered[rate_key] = now
        return DispatchResult(
            True,
            "executed",
            profile_name=profile.name,
            reward_title=event.reward_title,
        )

    def _find_reward(self, reward_key: str) -> tuple[ProfileConfig, tuple[Action, ...]] | None:
        for profile in self.config.profiles:
            actions = profile.rewards.get(reward_key)
            if actions:
                return profile, actions
        return None

    def _prune_seen(self, now: float) -> None:
        ttl = self.config.runtime.duplicate_ttl_seconds
        expired = [
            message_id
            for message_id, seen_at in self._seen_message_ids.items()
            if now - seen_at > ttl
        ]
        for message_id in expired:
            del self._seen_message_ids[message_id]


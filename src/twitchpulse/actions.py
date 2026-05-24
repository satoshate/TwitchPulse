from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, TypeAlias


class InvalidActionError(ValueError):
    """Raised when an action spec is invalid or unsafe."""


@dataclass(frozen=True)
class KeyAction:
    key: str


@dataclass(frozen=True)
class HoldAction:
    key: str
    seconds: float


@dataclass(frozen=True)
class MouseClickAction:
    button: str


@dataclass(frozen=True)
class WaitAction:
    seconds: float


@dataclass(frozen=True)
class SequenceAction:
    steps: tuple["Action", ...]


Action: TypeAlias = KeyAction | HoldAction | MouseClickAction | WaitAction | SequenceAction

KEY_ALIASES = {
    "spacebar": "space",
    "return": "enter",
    "esc": "escape",
    "control": "ctrl",
    "left_control": "ctrl",
    "right_control": "ctrl",
}

ALLOWED_KEYS = {
    *"abcdefghijklmnopqrstuvwxyz",
    *"0123456789",
    "space",
    "enter",
    "escape",
    "tab",
    "shift",
    "ctrl",
    "alt",
    "backspace",
    "delete",
    "insert",
    "home",
    "end",
    "pageup",
    "pagedown",
    "up",
    "down",
    "left",
    "right",
}
ALLOWED_KEYS.update({f"f{i}" for i in range(1, 25)})

MOUSE_ALIASES = {
    "lmb": "left",
    "left_mouse": "left",
    "leftbutton": "left",
    "rmb": "right",
    "right_mouse": "right",
    "rightbutton": "right",
    "mmb": "middle",
    "middle_mouse": "middle",
}
ALLOWED_MOUSE_BUTTONS = {"left", "right", "middle"}


def normalize_key(key: str) -> str:
    normalized = str(key).strip().lower()
    normalized = KEY_ALIASES.get(normalized, normalized)
    if normalized not in ALLOWED_KEYS:
        raise InvalidActionError(f"Unsupported or unsafe key: {key!r}")
    return normalized


def normalize_mouse_button(button: str) -> str:
    normalized = str(button).strip().lower()
    normalized = MOUSE_ALIASES.get(normalized, normalized)
    if normalized not in ALLOWED_MOUSE_BUTTONS:
        raise InvalidActionError(f"Unsupported mouse button: {button!r}")
    return normalized


def parse_seconds(value: Any, field: str) -> float:
    try:
        seconds = float(value)
    except (TypeError, ValueError) as exc:
        raise InvalidActionError(f"{field} must be a number") from exc
    if seconds < 0:
        raise InvalidActionError(f"{field} must be greater than or equal to zero")
    return seconds


def parse_action(spec: Any) -> Action:
    if isinstance(spec, str):
        return _parse_string_action(spec)
    if isinstance(spec, Mapping):
        return _parse_mapping_action(spec)
    raise InvalidActionError(f"Unsupported action spec: {spec!r}")


def parse_action_list(spec: Any) -> tuple[Action, ...]:
    if isinstance(spec, list | tuple):
        return tuple(parse_action(item) for item in spec)
    return (parse_action(spec),)


def _parse_string_action(spec: str) -> Action:
    raw = spec.strip()
    lowered = raw.lower()
    if not raw:
        raise InvalidActionError("Action cannot be empty")

    if lowered in MOUSE_ALIASES or lowered in ALLOWED_MOUSE_BUTTONS:
        return MouseClickAction(button=normalize_mouse_button(lowered))

    if lowered.startswith("hold:"):
        parts = raw.split(":", 2)
        if len(parts) != 3:
            raise InvalidActionError("Hold action format is hold:<key>:<seconds>")
        return HoldAction(
            key=normalize_key(parts[1]),
            seconds=parse_seconds(parts[2], "hold seconds"),
        )

    if lowered.startswith("mouse:") or lowered.startswith("click:"):
        _, button = raw.split(":", 1)
        return MouseClickAction(button=normalize_mouse_button(button))

    if lowered.startswith("wait:"):
        _, seconds = raw.split(":", 1)
        return WaitAction(seconds=parse_seconds(seconds, "wait seconds"))

    return KeyAction(key=normalize_key(raw))


def _parse_mapping_action(spec: Mapping[str, Any]) -> Action:
    action_type = str(spec.get("type", "")).strip().lower()
    if action_type == "key":
        return KeyAction(key=normalize_key(str(spec.get("key", ""))))
    if action_type == "hold":
        return HoldAction(
            key=normalize_key(str(spec.get("key", ""))),
            seconds=parse_seconds(
                spec.get("seconds", spec.get("duration", 1.0)),
                "hold seconds",
            ),
        )
    if action_type in {"mouse", "click"}:
        return MouseClickAction(button=normalize_mouse_button(str(spec.get("button", ""))))
    if action_type == "wait":
        return WaitAction(seconds=parse_seconds(spec.get("seconds", 0), "wait seconds"))
    if action_type == "sequence":
        steps = spec.get("steps")
        if not isinstance(steps, list | tuple):
            raise InvalidActionError("Sequence action requires a steps list")
        return SequenceAction(steps=tuple(parse_action(step) for step in steps))
    raise InvalidActionError(f"Unknown action type: {action_type!r}")


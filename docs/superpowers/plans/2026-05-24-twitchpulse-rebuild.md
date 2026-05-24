# TwitchPulse Rebuild Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the old monolithic Twitch Channel Points key bot with a modular, testable TwitchPulse package that uses current Twitch EventSub WebSocket behavior and safer Windows input targeting.

**Architecture:** Build a Python package under `src/twitchpulse` with separate modules for config, typed actions, dispatch, Twitch auth/EventSub, Windows discovery, and WinAPI input. Runtime code wires modules together; business logic stays unit-testable with fake backends.

**Tech Stack:** Python 3.14-compatible code, stdlib `unittest`, `aiohttp`, `websockets`, optional `psutil`, Windows `ctypes` APIs.

---

## Task 1: Project Skeleton and Tests First

**Files:**

- Create: `pyproject.toml`
- Create: `src/twitchpulse/__init__.py`
- Create: `tests/_path.py`
- Create: `tests/test_config.py`
- Create: `tests/test_actions.py`
- Create: `tests/test_dispatch.py`
- Create: `tests/test_auth.py`
- Create: `tests/test_eventsub.py`

- [ ] Write failing unit tests for config migration, action parsing, dispatch fail-closed behavior, auth scope checks, and EventSub message routing.
- [ ] Run `python -m unittest discover -s tests -v` and confirm the tests fail because modules do not exist yet.

## Task 2: Config and Action Core

**Files:**

- Create: `src/twitchpulse/config.py`
- Create: `src/twitchpulse/actions.py`
- Modify: `tests/test_config.py`
- Modify: `tests/test_actions.py`

- [ ] Implement dataclasses and loaders for new config.
- [ ] Implement legacy `bot_settings.json` migration.
- [ ] Implement typed action parsing for key press, key hold, mouse click, wait, and sequence actions.
- [ ] Run config and action tests.

## Task 3: Dispatch and Target Safety

**Files:**

- Create: `src/twitchpulse/dispatch.py`
- Modify: `tests/test_dispatch.py`

- [ ] Implement reward normalization, per-profile binding lookup, duplicate event suppression, and rate limiting.
- [ ] Make missing targets skip actions unless active-window fallback is explicitly enabled.
- [ ] Run dispatch tests.

## Task 4: Twitch Auth and EventSub

**Files:**

- Create: `src/twitchpulse/twitch/__init__.py`
- Create: `src/twitchpulse/twitch/auth.py`
- Create: `src/twitchpulse/twitch/eventsub.py`
- Modify: `tests/test_auth.py`
- Modify: `tests/test_eventsub.py`

- [ ] Implement token normalization, validate-response parsing, required-scope checks, and refresh request data.
- [ ] Implement EventSub message classification and a listener loop that can be tested through fake messages.
- [ ] Run auth and EventSub tests.

## Task 5: Windows Discovery and Input Backend

**Files:**

- Create: `src/twitchpulse/windows.py`
- Create: `src/twitchpulse/input_backend.py`
- Create: `tests/test_input_backend.py`

- [ ] Implement Windows target abstractions with a fake-friendly interface.
- [ ] Implement WinAPI `SendInput` key/mouse backend with explicit allowed key map.
- [ ] Add tests for command translation without emitting real input.

## Task 6: CLI and Runtime Wiring

**Files:**

- Create: `src/twitchpulse/__main__.py`
- Create: `src/twitchpulse/cli.py`
- Create: `src/twitchpulse/app.py`
- Create: `config.example.json`
- Create: `run_twitchpulse.bat`
- Create: `README.md`

- [ ] Implement CLI commands: `init`, `validate`, `doctor`, `simulate-redemption`, and `run`.
- [ ] Wire runtime dependencies only in `app.py`, keeping unit-testable code isolated.
- [ ] Document Twitch app setup, token flow limitations, Roblox/game limitations, and safe targeting defaults.

## Task 7: Verification and Cleanup

**Files:**

- Modify as needed based on test failures.

- [ ] Run `python -m unittest discover -s tests -v`.
- [ ] Run `python -m compileall src tests`.
- [ ] Run `python -m twitchpulse --help`.
- [ ] Run `python -m twitchpulse validate --config config.example.json`.
- [ ] Document remaining external verification requirements: real Twitch account, real token, target game window, and real redemption event.


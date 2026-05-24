# TwitchPulse Rebuild Design

Date: 2026-05-24

## Current Facts

- The old project is a small Python folder with many historical copies of one monolithic script.
- The original idea is useful: Twitch Channel Points custom reward redemptions trigger keyboard or mouse actions in a target game or app.
- Earlier versions used the global `keyboard` package; later versions moved between `pyautogui` and `pydirectinput`.
- The current script already uses Twitch EventSub WebSocket, but it does not validate tokens hourly, does not refresh tokens, has incomplete reconnect/revocation handling, and falls back to sending input to whatever window is active when target focusing fails.
- `git` is not available in the current PowerShell session, so branches/commits cannot be created from this environment.

## Current Twitch Requirements

Official Twitch docs checked on 2026-05-24:

- EventSub WebSocket connects to `wss://eventsub.wss.twitch.tv/ws`; a `session_welcome` message provides the session ID used for subscription creation.
- WebSocket EventSub subscription creation requires a user access token, not an app access token.
- `channel.channel_points_custom_reward_redemption.add` requires `channel:read:redemptions` or `channel:manage:redemptions`.
- Twitch requires third-party apps maintaining OAuth sessions to validate tokens on startup and hourly.
- Device Code Grant can work for public desktop-style clients without a client secret, but public refresh tokens can expire after 30 inactive days. Confidential Authorization Code flow with a client secret is more durable but stores a secret locally.

Sources:

- https://dev.twitch.tv/docs/eventsub/handling-websocket-events
- https://dev.twitch.tv/docs/api/reference/#create-eventsub-subscription
- https://dev.twitch.tv/docs/eventsub/eventsub-subscription-types/#channelchannel_points_custom_reward_redemptionadd
- https://dev.twitch.tv/docs/authentication/validate-tokens/
- https://dev.twitch.tv/docs/authentication/getting-tokens-oauth/
- https://dev.twitch.tv/docs/authentication/refresh-tokens/

## Design Goals

1. Keep the old idea, not the old architecture.
2. Fail closed: never send input to a random foreground window if the target app cannot be identified.
3. Avoid global keyboard hooks and multimedia-key side effects.
4. Support app/game profiles with deterministic matching by process name and window-title pattern.
5. Make Twitch auth diagnosable: validate token, check scopes, refresh when possible, and explain when re-auth is required.
6. Keep modules small enough to test independently.
7. Leave old files intact for reference while building the new package in `src/twitchpulse`.

## Architecture

TwitchPulse is split into five boundaries:

- `twitchpulse.config`: loads, validates, normalizes, and migrates configuration.
- `twitchpulse.actions`: parses reward bindings into typed key, hold, mouse, wait, and sequence actions.
- `twitchpulse.dispatch`: maps a Twitch redemption to an app profile and action list; applies dedupe and rate limits.
- `twitchpulse.twitch`: owns OAuth validation/refresh, Helix calls, EventSub WebSocket lifecycle, keepalive timeout, reconnect, revocation, and subscription creation.
- `twitchpulse.input` and `twitchpulse.windows`: Windows-only target discovery/focus and input injection.

The runtime app wires these boundaries together but does not contain business rules.

## Config Model

The new config is JSON with explicit sections:

- `twitch`: channel login, client ID, optional client secret, scopes, and token storage path.
- `runtime`: dry-run, log level, duplicate-event TTL.
- `targeting`: default mode and whether active-window fallback is allowed. The default is false.
- `profiles`: list of app profiles. Each profile has process names, title regexes, focus policy, and reward bindings.

Old `bot_settings.json` can be migrated:

- `twitch_channel_name` -> `twitch.channel_login`
- `twitch_client_id` -> `twitch.client_id`
- `twitch_oauth_token` -> token file or config token compatibility field
- `rewards` -> `profiles[0].rewards`
- `key_behavior.hold_keys` and `hold_duration_seconds` -> old simple key action conversion

## Input Strategy

Primary backend: WinAPI `SendInput` with scan-code key events and mouse flags via `ctypes`.

Reasons:

- It avoids the global hooks used by the old `keyboard` package.
- It is deterministic and does not depend on `pyautogui` key-name translation for WASD.
- It is easier to unit test via a fake backend.

Limitations:

- Some games or anti-cheat systems can ignore synthetic input.
- Elevated target apps may reject input from a non-elevated bot due Windows integrity boundaries.
- Roblox compatibility can improve with scancode `SendInput`, but cannot be guaranteed without testing on the target Roblox instance.

Fallbacks:

- `dry_run` backend for safe testing.
- Optional future backend for virtual controller/HID if a target game blocks `SendInput`.

## Targeting Strategy

The dispatcher resolves the target before executing actions:

1. Find the profile for the reward.
2. Find a visible window matching the profile process name or title regex.
3. If `focus_before_input` is true, focus that window.
4. If no target is found and `allow_active_window_fallback` is false, skip the action and log a structured warning.
5. Only execute input when targeting passes or the user explicitly enabled active-window fallback.

This directly addresses the old failure mode where a reward could send input to Windows or an unrelated app.

## EventSub Strategy

EventSub client behavior:

- Validate token on startup and every hour.
- Refresh token after a 401 when a refresh token exists.
- Create a WebSocket EventSub subscription within the welcome window.
- Handle `session_keepalive` by tracking timeout, not just relying on library pings.
- Handle `session_reconnect` by reconnecting to the provided URL.
- Handle `revocation` by surfacing the reason and stopping the affected subscription.
- Deduplicate messages by Twitch message ID because EventSub delivery is at least once.

## CLI

Commands:

- `python -m twitchpulse init`: write example config.
- `python -m twitchpulse auth-device`: use Twitch Device Code flow.
- `python -m twitchpulse validate`: validate config and OAuth token/scopes.
- `python -m twitchpulse doctor`: inspect Windows, target windows, and input backend availability.
- `python -m twitchpulse run`: start EventSub listener and dispatcher.
- `python -m twitchpulse simulate-redemption`: run a local reward event through the dispatcher.

## Testing

Unit tests cover:

- Old config migration and new config validation.
- Action parsing and invalid key rejection.
- Reward/profile resolution and fail-closed behavior.
- Token normalization, scope validation, and refresh request shape.
- EventSub message handling for welcome, keepalive, notification, reconnect, revocation, and duplicate IDs.
- Windows input backend command translation through fakes, without pressing real keys during tests.

Manual verification remains required for actual Twitch credentials and actual Roblox/game input because these depend on external accounts, active windows, and game anti-cheat/input policy.


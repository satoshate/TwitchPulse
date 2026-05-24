from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import argparse
import asyncio
import json
import platform
import sys

from .app import run_app
from .config import AppConfig, load_config
from .dispatch import Dispatcher, RedemptionEvent
from .input_backend import ActionRunner, DryRunInputBackend, WinSendInputBackend
from .token_store import StoredTokens, resolve_tokens, save_stored_tokens
from .twitch.auth import (
    REQUIRED_REDEMPTION_SCOPES,
    missing_required_scopes,
    poll_device_code_flow,
    start_device_code_flow,
    validate_access_token,
)
from .windows import StaticWindowDiscovery, WindowsTargetResolver


EXAMPLE_CONFIG = {
    "version": 1,
    "twitch": {
        "channel_login": "your_channel_login",
        "client_id": "your_client_id",
        "token_path": ".twitchpulse_tokens.json",
        "scopes": ["channel:read:redemptions"],
    },
    "runtime": {
        "dry_run": True,
        "log_level": "INFO",
        "duplicate_ttl_seconds": 600,
    },
    "targeting": {
        "allow_active_window_fallback": False,
    },
    "profiles": [
        {
            "name": "Roblox",
            "processes": ["RobloxPlayerBeta.exe"],
            "title_patterns": ["Roblox"],
            "focus_before_input": True,
            "rate_limit_seconds": 1.0,
            "rewards": {
                "Jump": "space",
                "Move Forward": "hold:w:0.75",
                "Left Click": "mouse:left",
            },
        }
    ],
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="twitchpulse")
    subcommands = parser.add_subparsers(dest="command", required=True)

    init_parser = subcommands.add_parser("init", help="write an example config")
    init_parser.add_argument("--config", default="config.json")
    init_parser.add_argument("--force", action="store_true")

    validate_parser = subcommands.add_parser("validate", help="validate config and token")
    validate_parser.add_argument("--config", default="config.json")
    validate_parser.add_argument("--online", action="store_true", help="force online token check")

    doctor_parser = subcommands.add_parser("doctor", help="inspect local Windows/runtime state")
    doctor_parser.add_argument("--config", default="config.json")
    doctor_parser.add_argument("--list-windows", action="store_true")

    simulate_parser = subcommands.add_parser(
        "simulate-redemption",
        help="route one local redemption through the dispatcher with dry-run input",
    )
    simulate_parser.add_argument("--config", default="config.json")
    simulate_parser.add_argument("--reward", required=True)
    simulate_parser.add_argument("--user", default="local-test")
    simulate_parser.add_argument("--allow-active-window-fallback", action="store_true")

    auth_parser = subcommands.add_parser("auth-device", help="authenticate with Twitch Device Code flow")
    auth_parser.add_argument("--config", default="config.json")

    run_parser = subcommands.add_parser("run", help="start TwitchPulse")
    run_parser.add_argument("--config", default="config.json")

    return parser


def run_cli(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "init":
            return _cmd_init(Path(args.config), args.force)
        if args.command == "validate":
            return _cmd_validate(Path(args.config), force_online=args.online)
        if args.command == "doctor":
            return _cmd_doctor(Path(args.config), list_windows=args.list_windows)
        if args.command == "simulate-redemption":
            return _cmd_simulate(args)
        if args.command == "auth-device":
            return asyncio.run(_cmd_auth_device(Path(args.config)))
        if args.command == "run":
            asyncio.run(run_app(args.config))
            return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    parser.error("unknown command")
    return 2


def _cmd_init(config_path: Path, force: bool) -> int:
    if config_path.exists() and not force:
        raise RuntimeError(f"Config already exists: {config_path}. Use --force to overwrite.")
    config_path.write_text(
        json.dumps(EXAMPLE_CONFIG, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Wrote {config_path}")
    return 0


def _cmd_validate(config_path: Path, force_online: bool = False) -> int:
    config = load_config(config_path)
    _print_config_summary(config)
    tokens = resolve_tokens(config)
    if not tokens.access_token:
        print("No access token configured; structural validation only.")
        return 0
    if force_online or tokens.access_token:
        return asyncio.run(_validate_token_online(config, tokens.access_token))
    return 0


async def _validate_token_online(config: AppConfig, access_token: str) -> int:
    import aiohttp

    async with aiohttp.ClientSession() as session:
        validation = await validate_access_token(session, access_token)
    missing = missing_required_scopes(validation.scopes, REQUIRED_REDEMPTION_SCOPES)
    if missing:
        print(f"Token missing required scopes: {', '.join(missing)}")
        return 1
    print(
        "Token OK: "
        f"login={validation.login}, user_id={validation.user_id}, "
        f"expires_in={validation.expires_in}s"
    )
    return 0


def _print_config_summary(config: AppConfig) -> None:
    reward_count = sum(len(profile.rewards) for profile in config.profiles)
    print(
        "Config OK: "
        f"channel={config.twitch.channel_login}, "
        f"profiles={len(config.profiles)}, rewards={reward_count}, "
        f"fallback={config.targeting.allow_active_window_fallback}"
    )


def _cmd_doctor(config_path: Path, list_windows: bool) -> int:
    config = load_config(config_path)
    print(f"Platform: {platform.platform()}")
    print(f"Dry-run mode: {config.runtime.dry_run}")
    try:
        WinSendInputBackend()
        print("WinSendInput backend: available")
    except Exception as exc:
        print(f"WinSendInput backend: unavailable ({exc})")

    if list_windows:
        resolver = WindowsTargetResolver()
        for window in resolver.discovery.list_windows():
            print(f"{window.hwnd}: {window.process_name} - {window.title}")
    return 0


def _cmd_simulate(args) -> int:
    config = load_config(args.config)
    if args.allow_active_window_fallback:
        config = replace(
            config,
            targeting=replace(config.targeting, allow_active_window_fallback=True),
        )
    backend = DryRunInputBackend()
    dispatcher = Dispatcher(
        config=config,
        targets=WindowsTargetResolver(StaticWindowDiscovery(())),
        executor=ActionRunner(backend),
    )
    result = dispatcher.handle_redemption(
        RedemptionEvent(
            message_id="local-simulated-message",
            reward_title=args.reward,
            user_name=args.user,
        )
    )
    print(f"Result: {result.reason}")
    print(f"Dry-run events: {backend.events}")
    return 0 if result.executed else 1


async def _cmd_auth_device(config_path: Path) -> int:
    config = load_config(config_path)
    import aiohttp

    async with aiohttp.ClientSession() as session:
        device = await start_device_code_flow(
            session,
            client_id=config.twitch.client_id,
            scopes=config.twitch.scopes,
        )
        print("Open this URL and approve TwitchPulse:")
        print(device.verification_uri)
        print(f"Code: {device.user_code}")
        token = await poll_device_code_flow(
            session,
            client_id=config.twitch.client_id,
            device_code=device.device_code,
            scopes=config.twitch.scopes,
            interval=device.interval,
            expires_in=device.expires_in,
        )

    token_path = Path(config.twitch.token_path)
    save_stored_tokens(
        token_path,
        StoredTokens.from_token_pair(token),
    )
    print(f"Wrote token data to {token_path}")
    print("Future validate/run commands will read this token file.")
    return 0


def main() -> None:
    raise SystemExit(run_cli())

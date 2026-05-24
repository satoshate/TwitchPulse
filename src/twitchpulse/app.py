from __future__ import annotations

from pathlib import Path
import asyncio
import logging

from .config import AppConfig, load_config
from .dispatch import Dispatcher
from .input_backend import ActionRunner, DryRunInputBackend, WinSendInputBackend
from .token_store import StoredTokens, resolve_tokens, save_stored_tokens
from .twitch.auth import (
    REQUIRED_REDEMPTION_SCOPES,
    AuthError,
    missing_required_scopes,
    refresh_access_token,
    validate_access_token,
)
from .twitch.eventsub import EventSubClient
from .windows import WindowsTargetResolver


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def build_dispatcher(config: AppConfig) -> Dispatcher:
    backend = DryRunInputBackend() if config.runtime.dry_run else WinSendInputBackend()
    return Dispatcher(
        config=config,
        targets=WindowsTargetResolver(),
        executor=ActionRunner(backend),
    )


async def run_app(config_path: str | Path) -> None:
    config = load_config(config_path)
    configure_logging(config.runtime.log_level)
    tokens = resolve_tokens(config)
    if not tokens.access_token:
        raise RuntimeError(
            "No Twitch access token configured. Run auth-device or set twitch.access_token."
        )

    import aiohttp

    async with aiohttp.ClientSession() as session:
        tokens = await ensure_valid_tokens(session, config, tokens)

        stop_event = asyncio.Event()
        client = EventSubClient(
            http_session=session,
            client_id=config.twitch.client_id,
            access_token=tokens.access_token or "",
            channel_login=config.twitch.channel_login,
            dispatcher=build_dispatcher(config),
        )
        listen_task = asyncio.create_task(client.listen_forever(stop_event))
        validation_task = asyncio.create_task(
            hourly_token_validation(session, config, tokens, client, stop_event)
        )
        done, pending = await asyncio.wait(
            {listen_task, validation_task},
            return_when=asyncio.FIRST_EXCEPTION,
        )
        stop_event.set()
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        for task in done:
            task.result()


async def ensure_valid_tokens(http_session, config: AppConfig, tokens: StoredTokens) -> StoredTokens:
    try:
        validation = await validate_access_token(http_session, tokens.access_token or "")
    except AuthError:
        if not tokens.refresh_token:
            raise
        refreshed = await refresh_access_token(
            http_session,
            client_id=config.twitch.client_id,
            refresh_token=tokens.refresh_token,
            client_secret=config.twitch.client_secret,
        )
        tokens = StoredTokens.from_token_pair(refreshed)
        save_stored_tokens(config.twitch.token_path, tokens)
        validation = await validate_access_token(http_session, tokens.access_token or "")

    missing = missing_required_scopes(validation.scopes, REQUIRED_REDEMPTION_SCOPES)
    if missing:
        raise RuntimeError(f"Token missing required scopes: {', '.join(missing)}")
    return tokens


async def hourly_token_validation(
    http_session,
    config: AppConfig,
    tokens: StoredTokens,
    client: EventSubClient,
    stop_event: asyncio.Event,
) -> None:
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=3600)
            return
        except asyncio.TimeoutError:
            tokens = await ensure_valid_tokens(http_session, config, tokens)
            client.access_token = tokens.access_token or client.access_token

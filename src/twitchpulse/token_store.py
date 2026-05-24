from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json

from .config import AppConfig
from .twitch.auth import TokenPair, normalize_access_token


@dataclass(frozen=True)
class StoredTokens:
    access_token: str | None = None
    refresh_token: str | None = None
    scopes: tuple[str, ...] = ()
    expires_in: int = 0
    token_type: str = "bearer"

    @classmethod
    def from_token_pair(cls, token_pair: TokenPair) -> "StoredTokens":
        return cls(
            access_token=token_pair.access_token,
            refresh_token=token_pair.refresh_token,
            scopes=token_pair.scopes,
            expires_in=token_pair.expires_in,
            token_type=token_pair.token_type,
        )


def load_stored_tokens(path: str | Path) -> StoredTokens | None:
    token_path = Path(path)
    if not token_path.exists():
        return None
    payload = json.loads(token_path.read_text(encoding="utf-8"))
    return StoredTokens(
        access_token=(
            normalize_access_token(payload["access_token"])
            if payload.get("access_token")
            else None
        ),
        refresh_token=payload.get("refresh_token"),
        scopes=tuple(str(scope) for scope in payload.get("scope", payload.get("scopes", ()))),
        expires_in=int(payload.get("expires_in", 0)),
        token_type=str(payload.get("token_type", "bearer")),
    )


def save_stored_tokens(path: str | Path, tokens: StoredTokens) -> None:
    token_path = Path(path)
    token_path.write_text(
        json.dumps(
            {
                "access_token": tokens.access_token,
                "refresh_token": tokens.refresh_token,
                "scope": list(tokens.scopes),
                "expires_in": tokens.expires_in,
                "token_type": tokens.token_type,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def resolve_tokens(config: AppConfig) -> StoredTokens:
    file_tokens = load_stored_tokens(config.twitch.token_path)
    access_token = config.twitch.access_token or (
        file_tokens.access_token if file_tokens else None
    )
    refresh_token = config.twitch.refresh_token or (
        file_tokens.refresh_token if file_tokens else None
    )
    scopes = file_tokens.scopes if file_tokens else ()
    expires_in = file_tokens.expires_in if file_tokens else 0
    token_type = file_tokens.token_type if file_tokens else "bearer"
    return StoredTokens(
        access_token=access_token,
        refresh_token=refresh_token,
        scopes=scopes,
        expires_in=expires_in,
        token_type=token_type,
    )


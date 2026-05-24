# Security

Do not commit Twitch OAuth tokens, refresh tokens, client secrets, `.env`, `config.json`, or `.twitchpulse_tokens.json`.

TwitchPulse reads local token data from `twitch.token_path`. The default `.gitignore` excludes the token file and local config, but users should still check `git status` before committing changes.

If a token is exposed, revoke it in Twitch immediately and generate a new one.


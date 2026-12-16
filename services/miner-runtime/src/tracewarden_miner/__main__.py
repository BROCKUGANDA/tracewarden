"""Entrypoint: reads configuration from the environment and serves the miner.

Environment:
    TW_MINER_HOTKEY          miner hotkey (required)
    TW_MINER_ANALYZER        analyzer name (default: rule-based)
    TW_VALIDATOR_SECRETS     comma-separated validator_hotkey=hex_secret pairs
                             (required unless TW_MINER_PUBLIC=1, which instead
                             accepts bittensor http_auth signed requests;
                             optional TW_MINER_ALLOWED_VALIDATORS allowlist)
    TW_MINER_HOST / TW_MINER_PORT (default 127.0.0.1:9100)
"""

from __future__ import annotations

import os

import uvicorn

from tracewarden_miner.analyzers import get_analyzer
from tracewarden_miner.auth import RequestAuthenticator
from tracewarden_miner.http_app import create_app
from tracewarden_miner.service import MinerService


def parse_secrets(raw: str) -> dict[str, bytes]:
    secrets: dict[str, bytes] = {}
    for pair in raw.split(","):
        pair = pair.strip()
        if not pair:
            continue
        hotkey, sep, hex_secret = pair.partition("=")
        if not sep or not hotkey or not hex_secret:
            raise ValueError(f"malformed secret entry {pair!r}; expected hotkey=hex_secret")
        secrets[hotkey] = bytes.fromhex(hex_secret)
    if not secrets:
        raise ValueError("no validator secrets configured")
    return secrets


def build_app_from_env():
    hotkey = os.environ.get("TW_MINER_HOTKEY", "")
    # http_auth verification binds signatures to the receiver hotkey; derive
    # it from TW_MINER_HOTKEY so public deployments only set one variable.
    if hotkey:
        os.environ.setdefault("TW_MINER_HOTKEY_SS58", hotkey)
    analyzer_name = os.environ.get("TW_MINER_ANALYZER", "rule-based")
    raw_secrets = os.environ.get("TW_VALIDATOR_SECRETS", "")
    public = os.environ.get("TW_MINER_PUBLIC", "").strip().lower() in ("1", "true", "yes")
    secrets = parse_secrets(raw_secrets) if raw_secrets.strip() else ({} if public else parse_secrets(raw_secrets))
    service = MinerService(hotkey, get_analyzer(analyzer_name))
    return create_app(service, RequestAuthenticator(secrets, allow_empty=public))


def main() -> None:
    host = os.environ.get("TW_MINER_HOST", "127.0.0.1")
    port = int(os.environ.get("TW_MINER_PORT", "9100"))
    uvicorn.run(build_app_from_env(), host=host, port=port)


if __name__ == "__main__":
    main()

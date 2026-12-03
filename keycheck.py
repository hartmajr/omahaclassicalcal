"""Does the Anthropic API key still authenticate?

The LLM-extraction sources are content-hash cached, so a weekly run calls
the model only when a source's page has changed. An expired or revoked key
therefore stays hidden for as long as the page stays the same, and then
fails on the one run that needed it. This asks the question every run.

The check is one GET of the model list: it costs no tokens and proves the
key authenticates. It does NOT prove the account has credit; a key that
passes here can still be refused at the model call for an empty balance.

The result goes into status.json, which is public. It carries the HTTP
status and the API's error type, never the key or any part of it.

A key check must never sink a build: every failure is a result, not an
exception.
"""

from __future__ import annotations

import os

import httpx

MODELS_URL = "https://api.anthropic.com/v1/models"
TIMEOUT_SECONDS = 15


def check_anthropic_key(api_key: str | None = None, *, get=None) -> dict:
    """Return {"status": ...} for the key in ANTHROPIC_API_KEY.

    status is one of:
      "ok"          the key authenticates
      "rejected"    the API refused it ("http" and "error" say how)
      "missing"     no key in the environment
      "unreachable" no answer from the API ("error" names the failure);
                    says nothing about the key either way

    `get` is the HTTP GET callable, replaceable in tests.
    """
    if api_key is None:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return {"status": "missing"}
    get = get or httpx.get
    try:
        resp = get(
            MODELS_URL,
            headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
            params={"limit": 1},
            timeout=TIMEOUT_SECONDS,
        )
    except Exception as exc:  # noqa: BLE001 -- a result, never a crash
        return {"status": "unreachable", "error": type(exc).__name__}

    if resp.status_code == 200:
        return {"status": "ok"}
    # 5xx and 529 are the API's trouble, not a verdict on the key.
    if resp.status_code >= 500:
        return {"status": "unreachable", "http": resp.status_code}
    return {"status": "rejected", "http": resp.status_code,
            "error": _error_type(resp)}


def _error_type(resp) -> str:
    """The API's error type ("authentication_error", ...). The message is
    left out: status.json is public and the type is all a reader needs."""
    try:
        kind = resp.json().get("error", {}).get("type")
    except Exception:  # noqa: BLE001 -- a non-JSON error page
        kind = None
    return str(kind)[:60] if kind else "unknown"

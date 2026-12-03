"""Tests for the Anthropic key check. No network: the HTTP GET is a fake.

    python tests/test_keycheck.py
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import keycheck  # noqa: E402

FAKE_KEY = "not-a-real-key-0123456789"


class FakeResponse:
    def __init__(self, status_code, body=None, text=None):
        self.status_code = status_code
        self._body = body
        self._text = text

    def json(self):
        if self._body is None:
            raise ValueError("not JSON")
        return self._body


def fake_get(response=None, raises=None, seen=None):
    def get(url, headers=None, params=None, timeout=None):
        if seen is not None:
            seen.update(url=url, headers=headers, params=params, timeout=timeout)
        if raises:
            raise raises
        return response
    return get


CHECKS = [0]


def check(name, got, want, failures):
    CHECKS[0] += 1
    if got != want:
        failures.append(name)
        print(f"FAIL {name}: expected {want}, got {got}")
    else:
        print(f"PASS {name}")


def main() -> int:
    failures: list[str] = []

    # 200 -> ok, and the request is the free model-list call with the key
    # in the header (never in the URL or the query string).
    seen: dict = {}
    got = keycheck.check_anthropic_key(
        FAKE_KEY, get=fake_get(FakeResponse(200, {"data": []}), seen=seen))
    check("200 is ok", got, {"status": "ok"}, failures)
    check("asks the model list", seen.get("url"), keycheck.MODELS_URL, failures)
    check("key travels in the header", seen["headers"].get("x-api-key"),
          FAKE_KEY, failures)
    check("key is not in the query", FAKE_KEY in json.dumps(seen["params"]),
          False, failures)
    check("has a timeout", seen.get("timeout"), keycheck.TIMEOUT_SECONDS, failures)

    # 401 -> rejected, with the API's error type.
    got = keycheck.check_anthropic_key(FAKE_KEY, get=fake_get(FakeResponse(
        401, {"type": "error", "error": {"type": "authentication_error",
                                         "message": "invalid x-api-key"}})))
    check("401 is rejected", got,
          {"status": "rejected", "http": 401, "error": "authentication_error"},
          failures)

    # A refusal whose body is not JSON still reports, without raising.
    got = keycheck.check_anthropic_key(
        FAKE_KEY, get=fake_get(FakeResponse(403, None)))
    check("non-JSON refusal", got,
          {"status": "rejected", "http": 403, "error": "unknown"}, failures)

    # A server error says nothing about the key.
    got = keycheck.check_anthropic_key(
        FAKE_KEY, get=fake_get(FakeResponse(529, {"error": {"type": "overloaded_error"}})))
    check("5xx is unreachable, not rejected", got,
          {"status": "unreachable", "http": 529}, failures)

    # A network failure is a result, never an exception.
    got = keycheck.check_anthropic_key(
        FAKE_KEY, get=fake_get(raises=TimeoutError("timed out")))
    check("network failure is unreachable", got,
          {"status": "unreachable", "error": "TimeoutError"}, failures)

    # No key: "missing", and the network is never touched.
    def must_not_call(*a, **k):
        raise AssertionError("the network was called with no key")
    saved = os.environ.pop("ANTHROPIC_API_KEY", None)
    try:
        got = keycheck.check_anthropic_key(get=must_not_call)
        check("no key is missing", got, {"status": "missing"}, failures)
        os.environ["ANTHROPIC_API_KEY"] = ""
        got = keycheck.check_anthropic_key(get=must_not_call)
        check("empty key is missing", got, {"status": "missing"}, failures)
        # The key is read from the environment when none is passed.
        os.environ["ANTHROPIC_API_KEY"] = FAKE_KEY
        seen = {}
        keycheck.check_anthropic_key(
            get=fake_get(FakeResponse(200, {}), seen=seen))
        check("reads the environment", seen["headers"].get("x-api-key"),
              FAKE_KEY, failures)
    finally:
        os.environ.pop("ANTHROPIC_API_KEY", None)
        if saved is not None:
            os.environ["ANTHROPIC_API_KEY"] = saved

    # status.json is public: an exception's text (which can quote the
    # request) is never echoed, only its class name; and whatever the API
    # puts in the error type is capped.
    got = keycheck.check_anthropic_key(
        FAKE_KEY, get=fake_get(raises=RuntimeError(f"header x-api-key: {FAKE_KEY}")))
    check("exception text is not echoed", FAKE_KEY in json.dumps(got),
          False, failures)
    got = keycheck.check_anthropic_key(FAKE_KEY, get=fake_get(FakeResponse(
        400, {"error": {"type": "x" * 500}})))
    check("error type is capped", len(got["error"]), 60, failures)

    total = CHECKS[0]
    print(f"\n{total - len(failures)}/{total} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

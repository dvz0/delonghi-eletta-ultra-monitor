"""Gigya (SAP CDC) login + JWT for My Coffee Lounge."""

from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request

GIGYA_BASE = "https://accounts.eu1.gigya.com"
GIGYA_POOLS = {
    "EU": "4_mXSplGaqrFT0H88TAjqJuA",
    "EU_US": "3_e5qn7USZK-QtsIso1wCelqUKAK_IVEsYshRIssQ-X-k55haiZXmKWDHDRul2e5Y2",
    "CH": "3_WP_c8OVu_yOoqYXN3Dq-Oi7nNkbS2bwqS3rQXJ6SPkodgE4FOpyuE_UVlrCuSGEm",
}
JWT_TTL = 90 * 24 * 60 * 60
SESSION_EXP = 7_776_000
JWT_RENEW_WITHIN = 24 * 60 * 60


class GigyaError(RuntimeError):
    def __init__(self, message: str, *, error_code: int = 0) -> None:
        super().__init__(message)
        self.error_code = error_code


def _post_form(
    url: str,
    body: dict[str, str],
    *,
    query: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
) -> dict:
    if query:
        url = f"{url}?{urllib.parse.urlencode(query)}"
    data = urllib.parse.urlencode(body).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def _check(payload: dict, step: str) -> None:
    code = int(payload.get("errorCode") or 0)
    if code:
        msg = payload.get("errorMessage") or payload.get("errorDetails") or "unknown"
        raise GigyaError(f"{step}: Gigya {code}: {str(msg)[:160]}", error_code=code)


def jwt_expires_at(token: str) -> int | None:
    """Read `exp` from a JWT payload. The signature is not checked."""
    try:
        segment = token.split(".")[1]
        padded = segment + "=" * (-len(segment) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
    except (IndexError, ValueError, json.JSONDecodeError, UnicodeError):
        return None
    exp = payload.get("exp") if isinstance(payload, dict) else None
    if isinstance(exp, bool) or not isinstance(exp, (int, float)):
        return None
    return int(exp)


def jwt_is_fresh(token: str, *, margin_seconds: int = JWT_RENEW_WITHIN, now: float | None = None) -> bool:
    exp = jwt_expires_at(token)
    if exp is None:
        return False
    current = time.time() if now is None else now
    return exp - current > margin_seconds


def login_and_jwt(email: str, password: str, *, preferred_pool: str = "EU") -> tuple[str, str]:
    """Return (pool_name, jwt). Tries preferred pool then the rest."""
    order = [preferred_pool] + [p for p in GIGYA_POOLS if p != preferred_pool]
    last_err: Exception | None = None
    for pool in order:
        api_key = GIGYA_POOLS[pool]
        try:
            login = _post_form(
                f"{GIGYA_BASE}/accounts.login",
                {
                    "loginID": email,
                    "password": password,
                    "targetEnv": "mobile",
                    "sessionExpiration": str(SESSION_EXP),
                    "include": "id_token,profile,data,preferences",
                },
                query={"apiKey": api_key},
            )
            _check(login, f"login/{pool}")
            session = login.get("sessionInfo") or {}
            token, secret = session.get("sessionToken"), session.get("sessionSecret")
            if isinstance(login.get("id_token"), str) and login["id_token"] and (not token or not secret):
                return pool, login["id_token"]
            if not token or not secret:
                raise GigyaError("login OK but sessionInfo incomplete")

            jwt_payload = _post_form(
                f"{GIGYA_BASE}/accounts.getJWT",
                {"expiration": str(JWT_TTL)},
                query={"apiKey": api_key, "secret": secret},
                headers={"Authorization": f"Bearer {token}"},
            )
            _check(jwt_payload, f"getJWT/{pool}")
            jwt = jwt_payload.get("id_token")
            if not isinstance(jwt, str) or not jwt:
                raise GigyaError("getJWT OK but no id_token")
            return pool, jwt
        except (GigyaError, urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            last_err = exc
            if isinstance(exc, GigyaError) and exc.error_code in {403042, 403001}:
                break
    raise GigyaError(f"Gigya login failed: {last_err}")

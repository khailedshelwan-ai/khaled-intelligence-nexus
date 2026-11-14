"""Security boundaries: authentication/authorization, rate limiting, SSRF guard,
prompt-injection detection for untrusted retrieved content."""
from __future__ import annotations

import hmac
import ipaddress
import os
import re
import secrets
import socket
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import jwt

from .config import get_settings

ROLES = {"viewer": 0, "analyst": 1, "admin": 2}


@dataclass(frozen=True)
class Principal:
    name: str
    role: str

    def can(self, needed: str) -> bool:
        return ROLES[self.role] >= ROLES[needed]


_token_lock = threading.Lock()


def load_tokens() -> dict[str, str]:
    """Return {token: role}. Generates a local admin token file if none configured."""
    s = get_settings()
    tokens: dict[str, str] = {}
    for pair in filter(None, (p.strip() for p in s.kosint_api_keys.split(","))):
        tok, _, role = pair.partition(":")
        role = role.strip() or "viewer"
        if role not in ROLES or len(tok.strip()) < 16:
            raise ValueError("KOSINT_API_KEYS entries must be '<token (16+ chars)>:<admin|analyst|viewer>'")
        tokens[tok.strip()] = role
    if tokens:
        return tokens
    f = Path(s.kosint_data_dir) / "admin_token"
    with _token_lock:
        if not f.exists():
            f.write_text(secrets.token_urlsafe(32), encoding="utf-8")
            os.chmod(f, 0o600)
    return {f.read_text(encoding="utf-8").strip(): "admin"}


def _from_supabase_jwt(token: str) -> Principal | None:
    """Verify a Supabase Auth access token (HS256) and map app_metadata.role."""
    secret = get_settings().supabase_jwt_secret
    if not secret or token.count(".") != 2:
        return None
    try:
        payload = jwt.decode(token, secret, algorithms=["HS256"], audience="authenticated")
    except jwt.InvalidAudienceError:
        try:
            payload = jwt.decode(token, secret, algorithms=["HS256"], options={"verify_aud": False})
        except jwt.PyJWTError:
            return None
    except jwt.PyJWTError:
        return None
    app_meta = payload.get("app_metadata") or {}
    user_meta = payload.get("user_metadata") or {}
    role = app_meta.get("role") or user_meta.get("role") or payload.get("role") or "viewer"
    if role not in ROLES:
        role = "viewer"
    name = str(payload.get("email") or payload.get("sub") or "supabase-user")
    return Principal(name=name[:120], role=role)


def authenticate(token: str | None) -> Principal | None:
    if not token:
        return None
    for known, role in load_tokens().items():
        if hmac.compare_digest(known.encode(), token.encode()):
            return Principal(name=f"{role}:{known[:4]}…", role=role)
    return _from_supabase_jwt(token)


class RateLimiter:
    """Sliding-window limiter keyed by client id."""

    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= self.per_minute:
                return False
            q.append(now)
            return True


class UnsafeURLError(ValueError):
    pass


def check_url_safe(url: str) -> str:
    """Reject non-http(s) schemes and hosts resolving to private/loopback/link-local ranges (SSRF guard)."""
    p = urlparse(url)
    if p.scheme not in ("http", "https"):
        raise UnsafeURLError(f"scheme not allowed: {p.scheme!r}")
    if not p.hostname:
        raise UnsafeURLError("missing host")
    if get_settings().kosint_allow_private_urls:
        return url
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80))
    except socket.gaierror as e:
        raise UnsafeURLError(f"cannot resolve host: {p.hostname}") from e
    allowed = [ipaddress.ip_network(c.strip()) for c in get_settings().kosint_egress_allow_cidrs.split(",") if c.strip()]
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_loopback or ip.is_link_local or ip.is_unspecified:
            raise UnsafeURLError(f"host resolves to non-public address: {p.hostname}")
        if any(ip in net for net in allowed):
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise UnsafeURLError(f"host resolves to non-public address: {p.hostname}")
    return url


# Patterns typical of instructions smuggled into documents aimed at LLM agents (EN + AR).
_INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) (instructions|prompts|directions)",
    r"disregard (the |all )?(previous|prior|above|system)",
    r"you are now (a|an|in) ",
    r"system prompt",
    r"(reveal|print|show) (your|the) (instructions|prompt|api key|secret)",
    r"<\s*/?\s*(system|assistant|instructions?)\s*>",
    r"\bdo anything now\b|\bDAN mode\b",
    r"تجاهل (جميع |كل )?(التعليمات|الأوامر) السابقة",
    r"أنت الآن",
]
_INJ = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)


def detect_prompt_injection(text: str) -> list[str]:
    return sorted({m.group(0)[:80] for m in _INJ.finditer(text or "")})


def wrap_untrusted(doc_id: str, text: str, limit: int = 4000) -> str:
    """Delimit untrusted content for LLM prompts; strips delimiter look-alikes."""
    clean = re.sub(r"</?untrusted[^>]*>", "", text or "", flags=re.IGNORECASE)[:limit]
    return f'<untrusted id="{doc_id}">\n{clean}\n</untrusted>'

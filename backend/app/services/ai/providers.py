"""Provider adapters. Each turns (system, user, schema) into a JSON string."""
from __future__ import annotations

import ipaddress
from typing import Any, Protocol
from urllib.parse import urlsplit

from ...core import crypto
from ...core.config import get_settings
from ...core.errors import AppError
from ...core.prefs import Prefs

DEFAULT_ANTHROPIC_MODEL = "claude-opus-5-6"
# Models that accept `effort` and the server-side refusal fallback.
_CURRENT = {"claude-opus-5-6", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-6", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}


class Provider(Protocol):
    name: str
    model: str
    is_local: bool
    endpoint: str

    def complete(self, system: str, user: str, schema: dict[str, Any]) -> str: ...


def secret_for(provider: str) -> tuple[str | None, str]:
    """Return (key, where it came from). Keys never leave the backend."""
    s = get_settings()
    env = {"anthropic": s.anthropic_api_key, "openai": s.openai_api_key, "gemini": s.gemini_api_key}.get(provider, "")
    if env:
        return env, "environment"
    stored = crypto.get_secret(f"ai-key:{provider}")
    return (stored, "credential store") if stored else (None, "none")


def is_loopback(url: str) -> bool:
    host = urlsplit(url).hostname or ""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def check_base_url(url: str) -> None:
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or (u.scheme == "http" and not is_loopback(url)):
        raise AppError("bad_ai_address", "Use an address on this computer, such as http://localhost:11434/v1, or a secure https address.")


DEFAULT_GEMINI_MODEL = "gemini-helium"
BAD_KEY = "The AI provider did not accept the API key. Please check it in AI settings."
CONNECT_TIMEOUT_S = 5.0  # per address, so an unreachable IPv6 address does not use up the whole answer time


class AnthropicProvider:
    name = "anthropic"
    is_local = False

    def __init__(self, key: str, model: str) -> None:
        import anthropic

        self._sdk = anthropic
        self.model = model or DEFAULT_ANTHROPIC_MODEL
        # Set here so that a stray environment variable cannot redirect health information.
        self.endpoint = get_settings().anthropic_url
        check_base_url(self.endpoint)
        self._client = anthropic.Anthropic(api_key=key, base_url=self.endpoint, timeout=anthropic.Timeout(get_settings().ai_timeout_s, connect=CONNECT_TIMEOUT_S), max_retries=1, http_client=anthropic.DefaultHttpxClient(follow_redirects=False))

    def complete(self, system: str, user: str, schema: dict[str, Any]) -> str:
        a = self._sdk
        config: dict[str, Any] = {"format": {"type": "json_schema", "schema": schema}}
        extra: dict[str, Any] = {}
        if self.model in _CURRENT:
            config["effort"] = "medium"
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        try:
            r = self._client.beta.messages.create(model=self.model, max_tokens=16000, system=system, messages=[{"role": "user", "content": user}], output_config=config, **extra)  # type: ignore[call-overload]
        except (a.AuthenticationError, a.PermissionDeniedError):
            raise AppError("ai_auth", BAD_KEY, 502) from None
        except a.NotFoundError:
            raise AppError("ai_model", "The AI provider does not recognise that model name.", 502) from None
        except a.RateLimitError:
            raise AppError("ai_busy", "The AI provider is busy or your limit was reached. Please try again later.", 503) from None
        except a.APIStatusError:
            raise AppError("ai_error", "The AI provider could not complete the request.", 502) from None
        except a.APIConnectionError:
            raise AppError("ai_unreachable", "The AI provider could not be reached.", 503) from None
        if r.stop_reason != "end_turn":
            raise AppError("ai_incomplete", "The AI provider did not give a complete answer.", 502)
        text = [b.text for b in r.content if b.type == "text"]
        return text[-1] if text else ""


class OpenAIProvider:
    """OpenAI, or any server that offers the same chat-completions interface."""

    def __init__(self, key: str, model: str, base_url: str = "", name: str = "") -> None:
        import openai

        if not model:
            raise AppError("ai_model", "Please enter a model name in AI settings.", 409)
        self._sdk = openai
        self.name = name or ("compatible" if base_url else "openai")
        self.model = model
        self.is_local = self.name == "compatible" and is_loopback(base_url)
        if base_url:
            check_base_url(base_url)
        self.endpoint = base_url or "https://api.openai.com/v1"
        self._client = openai.OpenAI(api_key=key, base_url=self.endpoint, timeout=openai.Timeout(get_settings().ai_timeout_s, connect=CONNECT_TIMEOUT_S), max_retries=1,
                                     # No redirects, and no system proxy for a local model: both could carry text off this computer.
                                     http_client=openai.DefaultHttpxClient(follow_redirects=False, trust_env=not self.is_local))

    def complete(self, system: str, user: str, schema: dict[str, Any]) -> str:
        o = self._sdk
        import json

        def call(fmt: dict[str, Any], sys_text: str) -> str:
            r = self._client.chat.completions.create(model=self.model, messages=[{"role": "system", "content": sys_text}, {"role": "user", "content": user}], response_format=fmt)  # type: ignore[call-overload]
            c = r.choices[0]
            if c.finish_reason != "stop" or getattr(c.message, "refusal", None):
                raise AppError("ai_incomplete", "The AI provider did not give a complete answer.", 502)
            return c.message.content or ""

        try:
            try:
                return call({"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}}, system)
            except o.BadRequestError as e:
                if "api key" in e.response.text.lower():  # Gemini answers 400, not 401, to a wrong key
                    raise AppError("ai_auth", BAD_KEY, 502) from None
                if self.name == "openai":
                    raise
                # Older local servers support only free-form JSON; the reply is validated either way.
                return call({"type": "json_object"}, f"{system}\n\nJSON schema:\n{json.dumps(schema)}")
        except (o.AuthenticationError, o.PermissionDeniedError):
            raise AppError("ai_auth", BAD_KEY, 502) from None
        except o.NotFoundError:
            raise AppError("ai_model", "The AI provider does not recognise that model name.", 502) from None
        except o.RateLimitError:
            raise AppError("ai_busy", "The AI provider is busy or your limit was reached. Please try again later.", 503) from None
        except o.APIStatusError:
            raise AppError("ai_error", "The AI provider could not complete the request.", 502) from None
        except o.APIConnectionError:
            raise AppError("ai_unreachable", "The AI provider could not be reached.", 503) from None


def gemini(key: str, model: str) -> OpenAIProvider:
    """Google Gemini through its OpenAI-compatible interface."""
    return OpenAIProvider(key, model or DEFAULT_GEMINI_MODEL, get_settings().gemini_url, "gemini")


def from_prefs(p: Prefs) -> Provider | None:
    """The configured provider, or None when AI is off or not fully set up."""
    if p.ai_provider == "none":
        return None
    key, _ = secret_for(p.ai_provider)
    if p.ai_provider == "compatible":
        return OpenAIProvider(key or "not-needed", p.ai_model, p.ai_base_url) if p.ai_base_url and p.ai_model else None
    if not key:
        return None
    if p.ai_provider == "gemini":
        return gemini(key, p.ai_model)
    return AnthropicProvider(key, p.ai_model) if p.ai_provider == "anthropic" else OpenAIProvider(key, p.ai_model) if p.ai_model else None

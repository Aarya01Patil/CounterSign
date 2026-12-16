"""One small client per AI service. All of them take a prompt and return JSON text.

Errors fall into three kinds, because each needs a different response:
  Temporary   wait and try again
  OutOfQuota  stop for today
  Rejected    retrying cannot help (bad key, bad request)
"""
import time
from dataclasses import dataclass

import httpx

from .config import Settings


class ProviderError(Exception):
    pass


class Temporary(ProviderError):
    def __init__(self, message: str, wait: float = 0):
        super().__init__(message)
        self.wait = wait


class OutOfQuota(ProviderError):
    pass


class Rejected(ProviderError):
    pass


@dataclass(frozen=True)
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    seconds: float


def _seconds(value: str | None) -> float:
    try:
        return float(value or 0)
    except ValueError:
        return 0


class Provider:
    name = ""
    label = ""
    per_minute = 60  # used to space out calls in shadow runs

    def __init__(self, model: str, transport: httpx.BaseTransport | None = None):
        self.model = model
        self._http = httpx.Client(timeout=120, transport=transport)

    def _request(self, system: str, user: str, schema: dict) -> tuple[str, dict, dict]:
        raise NotImplementedError

    def _parse(self, body: dict) -> tuple[str, int, int]:
        raise NotImplementedError

    def _limit_error(self, reply: httpx.Response, code: str, message: str) -> ProviderError:
        return Temporary(f"{self.label} is busy (rate limit)", _seconds(reply.headers.get("retry-after")))

    def complete(self, system: str, user: str, schema: dict) -> Completion:
        url, headers, payload = self._request(system, user, schema)
        started = time.perf_counter()
        try:
            reply = self._http.post(url, headers=headers, json=payload)
        except httpx.TransportError as exc:
            raise Temporary(f"Could not reach {self.label}") from exc
        took = time.perf_counter() - started
        if reply.status_code != 200:
            try:
                body = reply.json()
                error = body.get("error", {}) if isinstance(body, dict) else {}
            except ValueError:
                error = {}
            if not isinstance(error, dict):
                error = {"message": str(error)}
            code, message = str(error.get("code", "")), str(error.get("message", ""))[:300]
            if reply.status_code == 429:
                raise self._limit_error(reply, code, message)
            if reply.status_code >= 500 or reply.status_code == 408:
                raise Temporary(f"{self.label} had a temporary fault ({reply.status_code})")
            raise Rejected(f"{self.label} refused the request ({reply.status_code} {code}): {message}")
        try:
            text, tokens_in, tokens_out = self._parse(reply.json())
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise Temporary(f"{self.label} sent a reply in an unexpected format") from exc
        return Completion(text, tokens_in, tokens_out, round(took, 2))


class Gemini(Provider):
    """Google's Interactions API (checked against its documentation in December 2026)."""
    name, label, per_minute = "gemini", "Gemini", 10

    def __init__(self, key: str, model: str, transport=None):
        super().__init__(model, transport)
        self._key = key

    def _request(self, system, user, schema):
        return ("https://generativelanguage.googleapis.com/v1beta/interactions",
                {"x-goog-api-key": self._key, "Api-Revision": "2026-05-20"},
                {"model": self.model, "system_instruction": system, "input": user, "store": False,
                 "response_format": {"type": "text", "mime_type": "application/json", "schema": schema},
                 "generation_config": {"thinking_level": "low", "max_output_tokens": 4000}})

    def _parse(self, body):
        text = "".join(part["text"] for step in body["steps"] if step["type"] == "model_output"
                       for part in step["content"] if part["type"] == "text")
        usage = body.get("usage") or {}
        return text, usage.get("total_input_tokens", 0), (
            usage.get("total_output_tokens", 0) + usage.get("total_thought_tokens", 0))

    def _limit_error(self, reply, code, message):
        if code == "quota_exceeded":
            return OutOfQuota("Gemini's free daily limit is used up. It resets at midnight Pacific time.")
        return super()._limit_error(reply, code, message)


class ChatCompletions(Provider):
    """Groq, OpenRouter and Ollama all speak this format."""

    def __init__(self, name: str, label: str, url: str, key: str, model: str, per_minute: int, transport=None):
        super().__init__(model, transport)
        self.name, self.label, self.per_minute = name, label, per_minute
        self._url, self._key = url, key

    def _request(self, system, user, schema):
        payload = {"model": self.model, "temperature": 0,
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                   "response_format": {"type": "json_schema",
                                       "json_schema": {"name": "plan", "strict": True, "schema": schema}}}
        if self.name == "groq":
            payload["max_completion_tokens"] = 4000
            if "gpt-oss" in self.model:
                payload["reasoning_effort"] = "low"
        else:
            payload["max_tokens"] = 4000
        return self._url, ({"Authorization": f"Bearer {self._key}"} if self._key else {}), payload

    def _parse(self, body):
        usage = body.get("usage") or {}
        return (body["choices"][0]["message"]["content"] or "",
                usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))

    def _limit_error(self, reply, code, message):
        low = message.lower()
        if any(mark in low for mark in ("per day", "per-day", "(tpd)", "(rpd)")):
            return OutOfQuota(f"{self.label}'s free daily limit is used up.")
        return super()._limit_error(reply, code, message)


def build(name: str, s: Settings, transport=None) -> Provider | None:
    """None means that service has not been set up."""
    if name == "gemini" and s.gemini_key:
        return Gemini(s.gemini_key, s.gemini_model, transport)
    if name == "groq" and s.groq_key:
        # Groq allows 8,000 tokens a minute, and one ticket uses roughly 3,000.
        return ChatCompletions("groq", "Groq", "https://api.groq.com/openai/v1/chat/completions",
                               s.groq_key, s.groq_model, 2, transport)
    if name == "openrouter" and s.openrouter_key and s.openrouter_model:
        return ChatCompletions("openrouter", "OpenRouter", "https://openrouter.ai/api/v1/chat/completions",
                               s.openrouter_key, s.openrouter_model, 15, transport)
    if name == "ollama" and s.ollama_model:
        return ChatCompletions("ollama", "Ollama", f"{s.ollama_url}/v1/chat/completions",
                               "", s.ollama_model, 600, transport)
    return None


def available(s: Settings) -> list[str]:
    """Services that are set up: the preferred one first, then Gemini, then Groq."""
    order = dict.fromkeys([s.provider, "gemini", "groq"])
    return [n for n in order if build(n, s)]

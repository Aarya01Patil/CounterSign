"""Settings, read once from the environment (and a local .env file)."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


def _flag(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _approvers(raw: str) -> dict[str, str]:
    """APPROVERS="maya:long-code,sam:other-code" -> {code: name}"""
    result = {}
    for pair in filter(None, (p.strip() for p in raw.split(","))):
        name, _, code = pair.partition(":")
        if not name.strip() or len(code.strip()) < 12:
            raise RuntimeError("APPROVERS needs name:code pairs, with codes of 12+ characters")
        if code.strip() in result:
            raise RuntimeError("Two approvers share the same code. Each person needs their own.")
        result[code.strip()] = name.strip()
    return result


@dataclass(frozen=True)
class Settings:
    directory_mode: str = "simulated"  # simulated | graph
    provider: str = "gemini"
    gemini_key: str = field(default="", repr=False)
    gemini_model: str = "gemini-3.5-flash-lite"
    groq_key: str = field(default="", repr=False)
    groq_model: str = "openai/gpt-oss-120b"
    openrouter_key: str = field(default="", repr=False)
    openrouter_model: str = ""
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = ""
    daily_call_limit: int = 80
    database_url: str = ""
    approvers: dict = field(default_factory=dict, repr=False)
    session_secret: str = field(default="", repr=False)
    ticket_token: str = field(default="", repr=False)
    label_review: bool = True
    graph_tenant: str = ""
    graph_client_id: str = ""
    graph_secret: str = field(default="", repr=False)
    graph_writes: bool = False
    graph_max_users: int = 100

    def validate(self) -> None:
        if self.directory_mode not in {"simulated", "graph"}:
            raise RuntimeError("DIRECTORY_MODE must be 'simulated' or 'graph'")
        if self.directory_mode == "graph":
            if not (self.graph_tenant and self.graph_client_id and self.graph_secret):
                raise RuntimeError("Graph mode needs GRAPH_TENANT_ID, GRAPH_CLIENT_ID and GRAPH_CLIENT_SECRET")
            if not (self.approvers and self.session_secret and self.ticket_token):
                raise RuntimeError(
                    "Graph mode changes a real tenant, so APPROVERS, SESSION_SECRET and TICKET_API_TOKEN are required")
        if self.approvers and len(self.session_secret) < 32:
            raise RuntimeError("SESSION_SECRET must be at least 32 characters when APPROVERS is set")


def load_settings() -> Settings:
    load_dotenv(ROOT / ".env")
    g = os.getenv
    settings = Settings(
        directory_mode=g("DIRECTORY_MODE", "simulated").strip().lower(),
        provider=g("PROVIDER", "gemini").strip().lower(),
        gemini_key=g("GEMINI_API_KEY", "").strip(),
        gemini_model=g("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite",
        groq_key=g("GROQ_API_KEY", "").strip(),
        groq_model=g("GROQ_MODEL", "").strip() or "openai/gpt-oss-120b",
        openrouter_key=g("OPENROUTER_API_KEY", "").strip(),
        openrouter_model=g("OPENROUTER_MODEL", "").strip(),
        ollama_url=g("OLLAMA_URL", "http://localhost:11434").rstrip("/"),
        ollama_model=g("OLLAMA_MODEL", "").strip(),
        daily_call_limit=int(g("DAILY_CALL_LIMIT", "80")),
        database_url=g("DATABASE_URL", "").strip() or f"sqlite:///{(ROOT / 'data' / 'app.db').as_posix()}",
        approvers=_approvers(g("APPROVERS", "")),
        session_secret=g("SESSION_SECRET", "").strip(),
        ticket_token=g("TICKET_API_TOKEN", "").strip(),
        label_review=_flag("LABEL_REVIEW", True),
        graph_tenant=g("GRAPH_TENANT_ID", "").strip(),
        graph_client_id=g("GRAPH_CLIENT_ID", "").strip(),
        graph_secret=g("GRAPH_CLIENT_SECRET", "").strip(),
        graph_writes=_flag("GRAPH_WRITES_ENABLED"),
        graph_max_users=int(g("GRAPH_MAX_USERS", "100")),
    )
    settings.validate()
    return settings

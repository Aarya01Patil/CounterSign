"""The web app: a JSON API plus the static pages in app/static."""
import hashlib
import hmac
import json
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import Settings, load_settings
from .directory import DirectoryError, SimulatedDirectory
from .evaluation import all_runs, load_reviews, load_tickets, review_status, save_review, summarise
from .providers import available, build
from .schemas import Ticket
from .service import Refused, Service
from .store import Store

STATIC = Path(__file__).parent / "static"
COOKIE, SESSION_SECONDS = "session", 8 * 3600
# A spread of easy and awkward tickets for the demo queue. The first one here ends up at the top.
DEMO = ["T-032", "T-136", "T-073", "T-023", "T-026", "T-099", "T-135", "T-044", "T-131", "T-115"]


class NewTicket(BaseModel):
    requester: str = Field(max_length=120)
    subject: str = Field(min_length=3, max_length=160)
    body: str = Field(min_length=3, max_length=3000)
    identity_verified: bool = False
    approvals: list[str] = Field(default_factory=list, max_length=10)


class Approval(BaseModel):
    plan_hash: str = Field(min_length=64, max_length=64)


class Rejection(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class Login(BaseModel):
    code: str = Field(max_length=200)


class Review(BaseModel):
    verdict: Literal["agree", "disagree"]
    note: str = Field(default="", max_length=500)


def create_app(settings: Settings | None = None, store: Store | None = None, directory=None) -> FastAPI:
    s = settings or load_settings()
    s.validate()
    store = store or Store(s.database_url)
    if directory is None:
        if s.directory_mode == "graph":
            from .graph import GraphDirectory
            directory = GraphDirectory(s)
        else:
            directory = SimulatedDirectory(store.get_value("directory"), lambda d: store.set_value("directory", d))
    service = Service(s, store, directory)
    simulated = directory.mode == "simulated"
    failures: list[float] = []

    def fill_demo() -> None:
        rows = {r["id"]: r for r in load_tickets()}
        for number, source in reversed(list(enumerate(DEMO, 101))):
            service.create(Ticket(id=f"IT-{number}", **rows[source]["ticket"]), "demo data")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        service.recover()
        if simulated and not store.all_tickets():
            fill_demo()
        yield

    app = FastAPI(title="Countersign", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.service = service

    # --- who is asking ---
    def sign(text: str) -> str:
        return hmac.new(s.session_secret.encode(), text.encode(), hashlib.sha256).hexdigest()

    def current_user(request: Request) -> str | None:
        if not s.approvers:
            return "Demo reviewer"  # settings refuse this for a real tenant
        name, _, rest = request.cookies.get(COOKIE, "").partition("|")
        expires, _, signature = rest.partition("|")
        if not hmac.compare_digest(signature.encode(), sign(f"{name}|{expires}").encode()):
            return None
        return name if name in s.approvers.values() and int(expires) > time.time() else None

    def require_user(request: Request) -> str:
        user = current_user(request)
        if not user:
            raise HTTPException(401, "Please sign in first.")
        return user

    User = Annotated[str, Depends(require_user)]

    # --- safety around every request ---
    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method == "POST" and not request.headers.get("content-type", "").startswith("application/json"):
            return JSONResponse({"detail": "Send JSON."}, 415)  # also stops forms on other websites
        if int(request.headers.get("content-length") or 0) > 50_000:
            return JSONResponse({"detail": "That is too large."}, 413)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self'; "
            "frame-ancestors 'self'; base-uri 'none'; form-action 'self'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api") else "no-cache"
        return response

    @app.exception_handler(Refused)
    async def refused(_, exc: Refused):
        return JSONResponse({"detail": str(exc)}, 409)

    @app.exception_handler(DirectoryError)
    async def directory_problem(_, exc: DirectoryError):
        return JSONResponse({"detail": f"{exc} {exc.hint}"}, 502)

    # --- general ---
    @app.get("/healthz")
    def health():
        return {"ok": True}

    @app.get("/api/status")
    def status(request: Request):
        names = available(s)
        first = build(names[0], s) if names else None
        return {"directory": directory.mode, "writes": simulated or s.graph_writes,
                "planner": f"{first.label} · {first.model}" if first else None,
                "backup": build(names[1], s).label if len(names) > 1 else None,
                "sign_in": bool(s.approvers), "user": current_user(request), "label_review": s.label_review}

    @app.post("/api/login")
    def login(body: Login, response: Response, request: Request):
        recent = [t for t in failures if t > time.time() - 60]
        failures[:] = recent
        if len(recent) >= 8:
            raise HTTPException(429, "Too many attempts. Wait a minute and try again.")
        name = next((n for code, n in s.approvers.items() if hmac.compare_digest(code.encode(), body.code.encode())), None)
        if not name:
            failures.append(time.time())
            raise HTTPException(401, "That code was not recognised.")
        text = f"{name}|{int(time.time()) + SESSION_SECONDS}"
        local = request.url.hostname in ("localhost", "127.0.0.1")
        response.set_cookie(COOKIE, f"{text}|{sign(text)}", max_age=SESSION_SECONDS, httponly=True,
                            samesite="strict", secure=not local)
        store.record("signed_in", name)
        return {"user": name}

    @app.post("/api/logout")
    def logout(response: Response):
        response.delete_cookie(COOKIE)
        return {"ok": True}

    # --- tickets ---
    @app.get("/api/tickets")
    def list_tickets(user: User):
        return store.all_tickets()

    @app.post("/api/tickets", status_code=201)
    def create_ticket(body: NewTicket, request: Request):
        """Used by the form, or by another system that sends the X-Ticket-Token header."""
        sent = request.headers.get("x-ticket-token", "")
        if s.ticket_token and sent and hmac.compare_digest(sent.encode(), s.ticket_token.encode()):
            actor = "ticket system"
        else:
            actor = require_user(request)
            if not simulated:
                # Approvals must come from the service desk system, not from someone typing in a form.
                raise HTTPException(403, "With a real tenant, tickets can only arrive from the ticket system.")
        if len(store.all_tickets()) >= 200:
            raise HTTPException(409, "The queue is full. Reset the demo to start again.")
        number = store.count_up("ticket_number") + 200
        return service.create(Ticket(id=f"IT-{number}", **body.model_dump()), actor)

    @app.post("/api/tickets/{ticket_id}/plan")
    def make_plan(ticket_id: str, user: User):
        return service.plan(ticket_id, user)

    @app.post("/api/tickets/{ticket_id}/approve")
    def approve(ticket_id: str, body: Approval, user: User):
        row, passwords = service.approve(ticket_id, body.plan_hash, user)
        return {"ticket": row, "passwords": passwords}

    @app.post("/api/tickets/{ticket_id}/reject")
    def reject(ticket_id: str, body: Rejection, user: User):
        return service.reject(ticket_id, body.reason, user)

    @app.get("/api/people")
    def people(user: User):
        if not simulated:
            return []
        return [{"upn": u["upn"], "name": u["name"], "title": u["title"]} for u in directory.snapshot()["users"]]

    @app.post("/api/demo/reset")
    def reset(user: User):
        if not simulated:
            raise HTTPException(403, "Only the simulated company can be reset.")
        store.clear_tickets()
        directory.restore()
        store.record("demo_reset", user)
        fill_demo()
        return {"ok": True}

    # --- audit log ---
    @app.get("/api/audit")
    def audit_log(user: User, ticket: str = ""):
        return {"entries": store.audit_entries(ticket), "check": store.verify_audit()}

    @app.get("/api/audit/export")
    def audit_export(user: User):
        lines = "\n".join(json.dumps(e, ensure_ascii=False) for e in reversed(store.audit_entries(limit=10**9)))
        return Response(lines, media_type="application/x-ndjson",
                        headers={"Content-Disposition": "attachment; filename=audit-log.jsonl"})

    # --- shadow mode ---
    @app.get("/api/shadow")
    def shadow(user: User):
        return [summarise(p) for p in all_runs()]

    @app.get("/api/labels")
    def labels(user: User):
        reviews = load_reviews()
        return [{**r, "review": review_status(r, reviews), "note": reviews.get(r["id"], {}).get("note", "")}
                for r in load_tickets()]

    @app.post("/api/labels/{ticket_id}")
    def review_label(ticket_id: str, body: Review, user: User):
        if not s.label_review:
            raise HTTPException(403, "Label review is switched off on this site.")
        if not re.fullmatch(r"T-\d{3}", ticket_id) or ticket_id not in {r["id"] for r in load_tickets()}:
            raise HTTPException(404, "There is no such ticket.")
        save_review(ticket_id, body.verdict, body.note, user)
        return {"ok": True}

    # --- pages ---
    @app.get("/")
    def home():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app

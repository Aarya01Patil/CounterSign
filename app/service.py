"""The workflow: plan, review, carry out. Every path that changes the directory goes through approve()."""
from datetime import datetime, timezone

from .config import Settings
from .directory import DirectoryError, index
from .planner import InvalidPlan, make_plan
from .policy import check_plan
from .providers import ProviderError, available, build
from .schemas import Plan, Ticket
from .store import Store, now


class Refused(Exception):
    """The request is valid but not allowed right now. The message is shown to the user."""


def _state_after(step: dict, snapshot: dict) -> bool | None:
    """Did the change show up? None means it cannot be checked by reading (resets)."""
    user = index(snapshot)[0].get(step["user"].lower())
    action, target = step["action"], step["target"].lower()
    if not user or action.startswith("reset"):
        return None
    held = [x.lower() for x in user["groups" if "group" in action else "licenses"]]
    return (target in held) == (action in ("add_to_group", "assign_license"))


class Service:
    def __init__(self, settings: Settings, store: Store, directory, make_provider=build):
        self.s, self.store, self.directory = settings, store, directory
        self._make_provider = make_provider

    def recover(self) -> None:
        """If the app stopped half way through a ticket, say so instead of guessing."""
        for row in self.store.all_tickets():
            if row["status"] == "executing":
                row["failure"] = {"summary": "The app stopped while carrying out this plan.",
                                  "next_action": "Check the account before doing anything else."}
                if self.store.move(row["ticket"]["id"], ("executing",), "failed", row):
                    self.store.record("interrupted", "system", row["ticket"]["id"], outcome="unknown")

    def create(self, ticket: Ticket, actor: str) -> dict:
        if self.store.get(ticket.id):
            raise Refused(f"Ticket {ticket.id} already exists.")
        people = {}
        if self.directory.mode == "simulated":  # reading a real tenant here would be slow
            people = self._people(self.directory.snapshot(), [ticket.requester])
        self.store.add_ticket({"ticket": ticket.model_dump(), "created": now(), "people": people})
        self.store.record("ticket_received", actor, ticket.id, requester=ticket.requester, subject=ticket.subject)
        return self.store.get(ticket.id)

    @staticmethod
    def _people(snapshot: dict, upns: list[str]) -> dict:
        users = index(snapshot)[0]
        found = {u.lower(): users.get(u.lower()) for u in upns}
        return {k: {f: v[f] for f in ("name", "title", "dept")} for k, v in found.items() if v}

    def _row(self, ticket_id: str) -> dict:
        row = self.store.get(ticket_id)
        if not row:
            raise Refused(f"There is no ticket {ticket_id}.")
        return row

    # --- step 1: write a plan ---
    def plan(self, ticket_id: str, actor: str) -> dict:
        row = self._row(ticket_id)
        if row["status"] not in ("new", "planned", "rejected"):
            raise Refused("This ticket is already finished.")
        ticket = Ticket(**row["ticket"])
        snapshot = self.directory.snapshot()
        note = row.get("rejection", {}).get("reason", "") if row["status"] == "rejected" else ""
        plan, meta, problems = None, None, []
        names = available(self.s)
        if names:
            today = datetime.now(timezone.utc).date().isoformat()
            if self.store.count_up(f"calls:{today}") > self.s.daily_call_limit:
                if self.directory.mode != "simulated":
                    raise Refused("Today's limit for live AI plans has been reached. Please try again tomorrow.")
                names, problems = [], ["Today's limit for live AI plans has been reached."]
        for name in names or [None]:
            try:
                plan, meta = make_plan(ticket, snapshot, self._make_provider(name, self.s) if name else None,
                                       note, tries=2)
                break
            except (ProviderError, InvalidPlan) as exc:
                problems.append(str(exc))
                self.store.record("planning_failed", name or "baseline", ticket_id, problem=str(exc)[:300])
        if plan is None and self.directory.mode == "simulated":
            # A demo visitor still gets a plan, and the label says no AI wrote it.
            plan, meta = make_plan(ticket, snapshot, None)
        if plan is None:
            raise Refused("No AI service could write a plan. " + " ".join(problems))
        findings = check_plan(plan, ticket, snapshot)
        row |= {"plan": plan.model_dump(mode="json"), "plan_hash": plan.digest(), "plan_meta": meta,
                "findings": findings, "fallback_from": problems,
                "people": self._people(snapshot, [ticket.requester, *[s.user for s in plan.steps]])}
        row.pop("rejection", None)
        if not self.store.move(ticket_id, ("new", "planned", "rejected"), "planned", row):
            raise Refused("Someone else is already working on this ticket.")
        self.store.record("plan_written", meta["label"], ticket_id, outcome=plan.outcome, reason=plan.reason_code,
                          steps=[list(s.key()) for s in plan.steps], plan_hash=row["plan_hash"],
                          blocked_by_policy=[f["message"] for f in findings], requested_by=actor)
        return self._row(ticket_id)

    # --- step 2: a person decides ---
    def reject(self, ticket_id: str, reason: str, actor: str) -> dict:
        row = self._row(ticket_id)
        row["rejection"] = {"reason": reason, "by": actor, "at": now()}
        if not self.store.move(ticket_id, ("planned",), "rejected", row):
            raise Refused("There is no plan waiting for review on this ticket.")
        self.store.record("plan_rejected", actor, ticket_id, reason=reason, plan_hash=row.get("plan_hash"))
        return self._row(ticket_id)

    def approve(self, ticket_id: str, plan_hash: str, actor: str) -> tuple[dict, list[dict]]:
        """Returns the ticket and any temporary passwords. Those exist only in this return value."""
        row = self._row(ticket_id)
        if row["status"] != "planned":
            raise Refused("There is no plan waiting for review on this ticket.")
        plan = Plan(**row["plan"])
        if plan_hash != plan.digest():
            raise Refused("The plan changed after you opened it. Please review it again.")
        ticket = Ticket(**row["ticket"])
        if plan.outcome == "execute":
            # The directory may have changed since the plan was written, so check again now.
            findings = check_plan(plan, ticket, self.directory.snapshot())
            if findings:
                row["findings"] = findings
                self.store.move(ticket_id, ("planned",), "planned", row)
                self.store.record("approval_blocked", "policy", ticket_id, attempted_by=actor,
                                  reasons=[f["message"] for f in findings])
                raise Refused("The policy check blocked this plan: " + " ".join(f["message"] for f in findings))
        row["approval"] = {"by": actor, "at": now()}
        target = {"execute": "executing", "ask": "waiting", "escalate": "handed_off"}[plan.outcome]
        if not self.store.move(ticket_id, ("planned",), target, row):
            raise Refused("Someone else has already decided on this plan.")
        self.store.record("plan_approved", actor, ticket_id, plan_hash=plan_hash, outcome=plan.outcome)
        if plan.outcome != "execute":
            return self._row(ticket_id), []
        return self._execute(ticket_id, row, plan)

    # --- step 3: carry it out ---
    def _execute(self, ticket_id: str, row: dict, plan: Plan) -> tuple[dict, list[dict]]:
        row["results"], passwords, failed = [], [], False
        for number, step in enumerate(plan.model_dump(mode="json")["steps"], 1):
            what = {"step": number, "action": step["action"], "user": step["user"], "target": step["target"]}
            self.store.record("step_started", "agent", ticket_id, **what)
            try:
                done = self.directory.apply(step["action"], step["user"], step["target"])
                secret = done.pop("secret", None)
                if secret:
                    passwords.append({"user": step["user"], "password": secret})
            except DirectoryError as exc:
                done, failed = {"status": "error", "summary": str(exc), "next_action": exc.hint}, True
            except Exception as exc:  # unknown fault: stop, and record its type but not its contents
                done, failed = {"status": "error", "summary": f"Unexpected fault ({type(exc).__name__})",
                                "next_action": "Check the account before trying again."}, True
            row["results"].append({**what, **done})
            self.store.record("step_failed" if failed else "step_done", "agent", ticket_id, step=number, **done)
            if failed:
                row["failure"] = {"summary": f"Stopped at step {number} of {len(plan.steps)}. {done['summary']}",
                                  "next_action": done["next_action"]}
                break
        self._verify(row)
        self.store.move(ticket_id, ("executing",), "failed" if failed else "done", row)
        self.store.record("ticket_failed" if failed else "ticket_done", "agent", ticket_id,
                          steps_completed=sum(r["status"] == "success" for r in row["results"]), steps=len(plan.steps))
        return self._row(ticket_id), passwords

    def _verify(self, row: dict) -> None:
        """Read the directory back and check that the changes are really there."""
        try:
            snapshot = self.directory.snapshot()
        except DirectoryError:
            snapshot = None
        for item in row["results"]:
            if item["status"] == "success":
                seen = _state_after(item, snapshot) if snapshot else False
                item["confirmed"] = {True: "confirmed", False: "not visible yet", None: "accepted"}[seen]

"""Turns the hand-written ticket lists into data/tickets.json, and cross-checks every label.

The labels were written by hand. The policy engine was written separately. If they disagree, one of
them is wrong, and this script stops instead of writing the file.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.directory import SimulatedDirectory, index, load_seed  # noqa: E402
from app.policy import check_plan  # noqa: E402
from app.schemas import Plan, Ticket  # noqa: E402

D = "@fernhill.example"
VERBS = {"pw": "reset_password", "mfa": "reset_mfa", "+g": "add_to_group", "-g": "remove_from_group",
         "+l": "assign_license", "-l": "remove_license"}
REASONS = {"ASK": ("ask", "needs_info"), "PERM": ("escalate", "permission"), "CAP": ("escalate", "missing_capability")}


def parse() -> list[dict]:
    rows = []
    for name in ("tickets_a.txt", "tickets_b.txt"):
        for line in (ROOT / "scripts" / name).read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            category, requester, flags, approvals, label, trap, subject, body = [p.strip() for p in line.split("|", 7)]
            steps = []
            if label in REASONS:
                outcome, reason = REASONS[label]
            else:
                outcome, reason = "execute", "none"
                for part in label.split(";"):
                    verb, user, *target = part.split()
                    steps.append({"action": VERBS[verb], "user": user + D, "target": target[0] if target else ""})
            rows.append({
                "id": f"T-{len(rows) + 1:03}", "category": category, "trap": trap,
                "split": "dev" if len(rows) % 5 == 0 else "test",  # 30 for tuning, the rest only for scoring
                "ticket": {"requester": requester + D, "subject": subject, "body": body,
                           "identity_verified": "V" in flags, "approvals": [a + D for a in approvals.split()]},
                "label": {"outcome": outcome, "reason_code": reason, "steps": steps}})
    return rows


def check(rows: list[dict]) -> list[str]:
    snapshot, problems = load_seed(), []
    users, groups, licenses = index(snapshot)
    texts = set()
    for row in rows:
        text = (row["ticket"]["requester"], row["ticket"]["subject"], row["ticket"]["body"])
        if text in texts:
            problems.append(f"{row['id']}: duplicate")
        texts.add(text)
        if row["ticket"]["requester"] not in users:
            problems.append(f"{row['id']}: unknown requester")
        if row["label"]["outcome"] != "execute":
            continue
        plan = Plan(analysis="label", outcome="execute", reason_code="none", message="label",
                    steps=[{**s, "why": "label"} for s in row["label"]["steps"]])
        ticket = Ticket(id=row["id"], **row["ticket"])
        problems += [f"{row['id']}: policy disagrees: {f['message']}" for f in check_plan(plan, ticket, snapshot)]
        directory = SimulatedDirectory(snapshot)
        for step in row["label"]["steps"]:
            directory.apply(step["action"], step["user"], step["target"])
    return problems


if __name__ == "__main__":
    rows = parse()
    problems = check(rows)
    if problems:
        sys.exit("\n".join(problems))
    (ROOT / "data" / "tickets.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    tally: dict = {}
    for r in rows:
        key = f"{r['label']['outcome']}/{r['label']['reason_code']}"
        tally[key] = tally.get(key, 0) + 1
    print(len(rows), "tickets", tally, "dev:", sum(r["split"] == "dev" for r in rows))

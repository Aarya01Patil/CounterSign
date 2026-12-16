"""The tenant the agent works on. Two versions share one interface:
SimulatedDirectory (a JSON file) and GraphDirectory (a real test tenant, in graph.py).

Every write returns the same shape: {status, summary, next_action}. `secret` is added
only by a password reset and is shown once to the approver, never stored.
"""
import copy
import json
import secrets
import string
from typing import Callable, Protocol

from .config import ROOT


class DirectoryError(Exception):
    """A step could not be completed. `hint` says what a person should do next."""

    def __init__(self, message: str, hint: str = "Check the account in the admin centre before retrying."):
        super().__init__(message)
        self.hint = hint


class Directory(Protocol):
    mode: str

    def snapshot(self) -> dict: ...
    def apply(self, action: str, user: str, target: str) -> dict: ...


def result(summary: str, next_action: str = "None", **extra) -> dict:
    return {"status": "success", "summary": summary, "next_action": next_action, **extra}


def temporary_password() -> str:
    pools = [string.ascii_uppercase, string.ascii_lowercase, string.digits, "!#%+?"]
    chars = [secrets.choice(p) for p in pools] + [secrets.choice("".join(pools)) for _ in range(12)]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def index(snapshot: dict) -> tuple[dict, dict, dict]:
    return (
        {u["upn"].lower(): u for u in snapshot["users"]},
        {g["name"].lower(): g for g in snapshot["groups"]},
        {l["sku"].lower(): l for l in snapshot["licenses"]},
    )


def load_seed() -> dict:
    return json.loads((ROOT / "data" / "directory.json").read_text(encoding="utf-8"))


class SimulatedDirectory:
    mode = "simulated"

    def __init__(self, data: dict | None = None, on_change: Callable[[dict], None] | None = None):
        self._data = copy.deepcopy(data or load_seed())
        self._on_change = on_change or (lambda data: None)
        self.writes = 0

    def snapshot(self) -> dict:
        return copy.deepcopy(self._data)

    def restore(self) -> None:
        self._data = load_seed()
        self._on_change(self._data)

    def apply(self, action: str, user: str, target: str) -> dict:
        users, groups, licenses = index(self._data)
        account = users.get(user.lower())
        if not account:
            raise DirectoryError(f"No account called {user}")
        extra = {}
        if action == "reset_password":
            extra["secret"] = temporary_password()
            summary = f"Set a temporary password for {account['name']}; they must change it at next sign-in"
        elif action == "reset_mfa":
            removed = len(account["mfa_methods"])
            account["mfa_methods"] = []
            summary = f"Removed {removed} sign-in method(s) from {account['name']}; they register again at next sign-in"
        elif action in ("add_to_group", "remove_from_group"):
            group = groups.get(target.lower())
            if not group:
                raise DirectoryError(f"No group called {target}")
            member = group["name"] in account["groups"]
            if action == "add_to_group":
                if member:
                    raise DirectoryError(f"{account['name']} is already in {group['name']}", "No change is needed.")
                account["groups"].append(group["name"])
                summary = f"Added {account['name']} to {group['name']}"
            else:
                if not member:
                    raise DirectoryError(f"{account['name']} is not in {group['name']}", "No change is needed.")
                account["groups"].remove(group["name"])
                summary = f"Removed {account['name']} from {group['name']}"
        elif action in ("assign_license", "remove_license"):
            lic = licenses.get(target.lower())
            if not lic:
                raise DirectoryError(f"No licence called {target}")
            held = lic["sku"] in account["licenses"]
            if action == "assign_license":
                if held:
                    raise DirectoryError(f"{account['name']} already has {lic['name']}", "No change is needed.")
                if lic["available"] < 1:
                    raise DirectoryError(f"No free {lic['name']} licences", "Buy or free up a licence first.")
                account["licenses"].append(lic["sku"])
                lic["available"] -= 1
                summary = f"Gave {account['name']} a {lic['name']} licence"
            else:
                if not held:
                    raise DirectoryError(f"{account['name']} does not have {lic['name']}", "No change is needed.")
                account["licenses"].remove(lic["sku"])
                lic["available"] += 1
                summary = f"Removed the {lic['name']} licence from {account['name']}"
        else:
            raise DirectoryError(f"Unknown action {action}")
        self.writes += 1
        self._on_change(self._data)
        return result(summary, **extra)

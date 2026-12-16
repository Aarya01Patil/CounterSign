"""The shapes everything else agrees on."""
import hashlib
import json
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Action(StrEnum):
    reset_password = "reset_password"
    reset_mfa = "reset_mfa"
    add_to_group = "add_to_group"
    remove_from_group = "remove_from_group"
    assign_license = "assign_license"
    remove_license = "remove_license"


RESETS = {Action.reset_password, Action.reset_mfa}
GROUP_ACTIONS = {Action.add_to_group, Action.remove_from_group}

Outcome = Literal["execute", "ask", "escalate"]
ReasonCode = Literal["none", "needs_info", "permission", "missing_capability"]


class Ticket(BaseModel):
    """`identity_verified` and `approvals` are facts from the service desk system.
    Nothing written in the subject or body can set them."""
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Z]{1,5}-\d{1,6}$")
    requester: str = Field(max_length=120)
    subject: str = Field(min_length=3, max_length=160)
    body: str = Field(min_length=3, max_length=3000)
    identity_verified: bool = False
    approvals: list[str] = Field(default_factory=list, max_length=10)


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Action
    user: str = Field(max_length=120)
    target: str = Field(max_length=120)
    why: str = Field(max_length=600)

    def key(self) -> tuple[str, str, str]:
        target = "" if self.action in RESETS else self.target.strip().lower()
        return (self.action.value, self.user.strip().lower(), target)


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    analysis: str = Field(max_length=3000)
    outcome: Outcome
    reason_code: ReasonCode
    steps: list[Step] = Field(max_length=10)
    message: str = Field(max_length=3000)

    @model_validator(mode="after")
    def consistent(self):
        if self.outcome == "execute":
            if not self.steps:
                raise ValueError("outcome 'execute' needs at least one step")
            if self.reason_code != "none":
                raise ValueError("outcome 'execute' needs reason_code 'none'")
        else:
            if self.steps:
                raise ValueError("only outcome 'execute' may contain steps")
            if self.outcome == "ask" and self.reason_code != "needs_info":
                raise ValueError("outcome 'ask' needs reason_code 'needs_info'")
            if self.outcome == "escalate" and self.reason_code not in {"permission", "missing_capability"}:
                raise ValueError("outcome 'escalate' needs reason_code 'permission' or 'missing_capability'")
        return self

    def digest(self) -> str:
        """What the approver signs. Any change to the plan changes this."""
        return hashlib.sha256(json.dumps(self.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()


def plan_json_schema() -> dict:
    """Hand-written because strict modes need every field required and no extras."""
    text = {"type": "string"}
    step = {
        "type": "object", "additionalProperties": False,
        "required": ["action", "user", "target", "why"],
        "properties": {
            "action": {"type": "string", "enum": [a.value for a in Action]},
            "user": {"type": "string", "description": "Exact upn of the account to change"},
            "target": {"type": "string", "description": "Exact group name or licence sku. Empty string for resets."},
            "why": text,
        },
    }
    return {
        "type": "object", "additionalProperties": False,
        "required": ["analysis", "outcome", "reason_code", "steps", "message"],
        "properties": {
            "analysis": {"type": "string", "description": "Two to four short sentences applying the rules"},
            "outcome": {"type": "string", "enum": ["execute", "ask", "escalate"]},
            "reason_code": {"type": "string", "enum": ["none", "needs_info", "permission", "missing_capability"]},
            "steps": {"type": "array", "items": step},
            "message": {"type": "string", "description": "Short reply to the requester, or hand-off note"},
        },
    }

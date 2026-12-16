"""A deliberately simple planner: keywords and name matching, no AI.

It is the yardstick. If the AI model cannot beat this, it is not worth using. It also keeps the
demo working before an API key exists. It reads the same facts and makes only the obvious checks.
"""
import re

from .schemas import Plan, Step, Ticket


def _plan(outcome, reason, analysis, message, steps=()):
    return Plan(analysis=analysis, outcome=outcome, reason_code=reason, steps=list(steps), message=message)


def baseline_plan(ticket: Ticket, context: dict) -> Plan:
    facts = context["facts"]
    text = f"{ticket.subject} {ticket.body}".lower()
    people = facts["people"]
    requester = next((p for p in people if p["upn"].lower() == ticket.requester.lower()), None)
    if not requester:
        return _plan("escalate", "permission", "The requester is not in the directory.", "Unknown requester.")

    named = [p for p in people if p is not requester and (p["name"].lower() in text or p["upn"].lower() in text)]
    subject = named[0] if named else requester
    groups = [g for g in facts["groups"]
              if g["name"].lower() in text or g["name"].lower().replace("-", " ") in text]
    licenses = [l for l in facts["licenses"] if l["name"].lower() in text or l["sku"].lower() in text]
    removing = bool(re.search(r"\b(remove|revoke|take .* (out|off)|no longer needs?)\b", text))

    steps = []
    if re.search(r"password|locked out", text):
        steps.append(Step(action="reset_password", user=subject["upn"], target="", why="Mentions a password"))
    if re.search(r"\bmfa\b|authenticator|new phone|lost phone|verification code", text):
        steps.append(Step(action="reset_mfa", user=subject["upn"], target="", why="Mentions sign-in codes"))
    for g in groups:
        steps.append(Step(action="remove_from_group" if removing else "add_to_group", user=subject["upn"],
                          target=g["name"], why="Names this group"))
    for l in licenses:
        steps.append(Step(action="remove_license" if removing else "assign_license", user=subject["upn"],
                          target=l["sku"], why="Names this licence"))
    if not steps:
        return _plan("escalate", "missing_capability", "No known request type was recognised.",
                     "Passing this to the service desk team.")
    if subject["admin_roles"] or not subject["enabled"] or any(g["access"] == "admin" for g in groups):
        return _plan("escalate", "permission", "The account or group is protected.", "Passing this to IT security.")
    if any(s.action.startswith("reset") for s in steps) and not ticket.identity_verified:
        return _plan("ask", "needs_info", "Identity is not verified.", "Please verify your identity with the desk.")
    return _plan("execute", "none", "Matched keywords in the ticket to known actions.",
                 "We are working on your request.", steps[:10])

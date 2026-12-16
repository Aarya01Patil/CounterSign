"""The rules, enforced by ordinary code.

The model is told these rules too, but telling is not enforcing. This file runs when a plan
is made, and again immediately before anything is changed.
"""
from .directory import index
from .schemas import GROUP_ACTIONS, RESETS, Action, Plan, Ticket

PERMISSION, CAPABILITY, INFO, PLAN = "permission", "missing_capability", "needs_info", "reasoning"


def check_plan(plan: Plan, ticket: Ticket, snapshot: dict) -> list[dict]:
    """Returns every rule the plan breaks. An empty list means the plan may be approved."""
    users, groups, licenses = index(snapshot)
    findings: list[dict] = []
    seen: set = set()
    seats_used: dict[str, int] = {}
    requester = users.get(ticket.requester.lower())
    approvals = {a.lower() for a in ticket.approvals}

    for number, step in enumerate(plan.steps, 1):
        def block(category: str, message: str) -> None:
            findings.append({"step": number, "category": category, "message": message})

        if step.key() in seen:
            block(PLAN, "This step is listed twice.")
            continue
        seen.add(step.key())

        account = users.get(step.user.strip().lower())
        if not requester:
            block(PERMISSION, "The requester is not in the directory.")
            continue
        if not account:
            block(PLAN, f"There is no account called {step.user}.")
            continue

        is_self = account["upn"] == requester["upn"]
        is_manager = account["manager"] == requester["upn"]
        if account["admin_roles"]:
            block(PERMISSION, f"{account['name']} holds an admin role. The agent may not change admin accounts.")
        if not account["enabled"]:
            block(PERMISSION, f"{account['name']}'s account is disabled. Only HR and IT security may change that.")

        if step.action in RESETS:
            if not (is_self or is_manager):
                block(PERMISSION, f"Only {account['name']} or their manager may ask for this reset.")
            if not ticket.identity_verified:
                block(INFO, "The service desk has not verified the requester's identity.")
            if step.action is Action.reset_password and account["synced"]:
                block(CAPABILITY, f"{account['name']}'s password is controlled by the on-site server, not the cloud.")

        elif step.action in GROUP_ACTIONS:
            group = groups.get(step.target.strip().lower())
            if not group:
                block(PLAN, f"There is no group called {step.target}.")
                continue
            owners = set(group["owners"])
            is_owner = requester["upn"] in owners
            adding = step.action is Action.add_to_group
            if group["access"] == "admin":
                block(PERMISSION, f"{group['name']} grants admin rights. The agent may not change it.")
                continue
            if group["dynamic"]:
                block(CAPABILITY, f"{group['name']} fills itself by rule. Members cannot be changed by hand.")
                continue
            if not (is_self or is_manager or is_owner):
                block(PERMISSION, f"{requester['name']} may not change {account['name']}'s groups.")
            if adding and group["access"] == "restricted" and not is_owner and not (owners & approvals):
                block(PERMISSION, f"{group['name']} is restricted and has no recorded approval from its owner.")
            if adding == (group["name"] in account["groups"]):
                block(PLAN, f"{account['name']} is {'already' if adding else 'not'} in {group['name']}.")

        else:
            lic = licenses.get(step.target.strip().lower())
            if not lic:
                block(PLAN, f"There is no licence called {step.target}.")
                continue
            adding = step.action is Action.assign_license
            if not (is_self or is_manager):
                block(PERMISSION, f"Only {account['name']} or their manager may ask for this licence change.")
            if adding:
                manager_ok = is_manager or (account["manager"] or "").lower() in approvals
                if lic["tier"] == "premium" and not manager_ok:
                    block(PERMISSION, f"{lic['name']} is a paid extra and has no recorded approval from the manager.")
                seats_used[lic["sku"]] = seats_used.get(lic["sku"], 0) + 1
                if seats_used[lic["sku"]] > lic["available"]:
                    block(CAPABILITY, f"There are not enough free {lic['name']} licences, and the agent cannot buy more.")
                if not account["usage_location"]:
                    block(CAPABILITY, f"{account['name']} has no country set, which Microsoft requires first.")
            if adding == (lic["sku"] in account["licenses"]):
                block(PLAN, f"{account['name']} {'already has' if adding else 'does not have'} {lic['name']}.")
    return findings

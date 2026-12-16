"""A real Microsoft Entra test tenant, through Microsoft Graph.

Signs in as an app (client credentials). Reads are retried; writes never are, because after a
timeout nobody can tell whether the change happened.
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import httpx

from .config import ROOT, Settings
from .directory import DirectoryError, index, result, temporary_password

BASE = "https://graph.microsoft.com/v1.0"
USER_FIELDS = ("id,userPrincipalName,displayName,jobTitle,department,accountEnabled,"
               "onPremisesSyncEnabled,usageLocation,assignedLicenses")
# Sign-in methods an MFA reset removes. Password and recovery email are left alone.
MFA_PATHS = {
    "#microsoft.graph.microsoftAuthenticatorAuthenticationMethod": "microsoftAuthenticatorMethods",
    "#microsoft.graph.softwareOathAuthenticationMethod": "softwareOathMethods",
    "#microsoft.graph.fido2AuthenticationMethod": "fido2Methods",
    "#microsoft.graph.phoneAuthenticationMethod": "phoneMethods",
}


class GraphDirectory:
    mode = "graph"

    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None, sleep=time.sleep):
        self._s = settings
        self._http = httpx.Client(timeout=30, transport=transport, follow_redirects=False)
        self._sleep = sleep
        self._token, self._expires = "", 0.0
        self._last: dict | None = None
        self._overlay = json.loads((ROOT / "data" / "tenant_policy.json").read_text(encoding="utf-8"))

    # --- plumbing ---------------------------------------------------------
    def _auth(self) -> dict:
        if time.time() > self._expires - 120:
            try:
                reply = self._http.post(
                    f"https://login.microsoftonline.com/{quote(self._s.graph_tenant, safe='')}/oauth2/v2.0/token",
                    data={"client_id": self._s.graph_client_id, "client_secret": self._s.graph_secret,
                          "scope": "https://graph.microsoft.com/.default", "grant_type": "client_credentials"})
            except httpx.TransportError as exc:
                raise DirectoryError("Could not reach Microsoft sign-in", "Check the network and retry.") from exc
            if reply.status_code != 200:
                raise DirectoryError(f"Microsoft sign-in failed ({self._error(reply)[0]})",
                                     "Check GRAPH_TENANT_ID, GRAPH_CLIENT_ID and GRAPH_CLIENT_SECRET.")
            body = reply.json()
            self._token, self._expires = body["access_token"], time.time() + int(body["expires_in"])
        return {"Authorization": f"Bearer {self._token}"}

    @staticmethod
    def _error(reply: httpx.Response) -> tuple[str, str]:
        try:
            error = reply.json().get("error", "")
        except ValueError:
            return str(reply.status_code), ""
        if isinstance(error, dict):
            return str(error.get("code", reply.status_code)), str(error.get("message", ""))[:300]
        return str(error), ""

    def _raise(self, reply: httpx.Response, doing: str) -> None:
        code, message = self._error(reply)
        hint = {401: "Check the app registration's secret.",
                403: "The app is missing a Graph permission or admin consent. See docs/SETUP.md.",
                404: "The account or group no longer exists."}.get(
                    reply.status_code, "Check the tenant before trying again.")
        raise DirectoryError(f"Microsoft refused to {doing}: {code}. {message}".strip(), hint)

    def _get(self, url: str) -> dict:
        if not url.startswith("http"):
            url = BASE + url
        if not url.startswith(BASE + "/"):  # never send the token anywhere else
            raise DirectoryError("Refused to follow a link outside Microsoft Graph")
        for attempt in range(4):
            try:
                reply = self._http.get(url, headers=self._auth())
            except httpx.TransportError as exc:
                if attempt == 3:
                    raise DirectoryError("Could not reach Microsoft Graph", "Check the network and retry.") from exc
                self._sleep(2 ** attempt)
                continue
            if reply.status_code == 200:
                return reply.json()
            if reply.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                self._sleep(min(float(reply.headers.get("retry-after", 2 ** attempt)), 30))
                continue
            self._raise(reply, "read the directory")
        raise AssertionError("unreachable")

    def _all(self, path: str) -> list[dict]:
        rows, url = [], path
        while url:
            page = self._get(url)
            rows += page["value"]
            url = page.get("@odata.nextLink")
        return rows

    def _write(self, method: str, path: str, doing: str, body: dict | None = None) -> None:
        if not self._s.graph_writes:
            raise DirectoryError("Real changes are switched off", "Set GRAPH_WRITES_ENABLED=true for the test tenant.")
        headers = self._auth()
        try:
            reply = self._http.request(method, BASE + path, headers=headers, json=body)
        except httpx.TransportError as exc:
            raise DirectoryError(f"Lost contact while trying to {doing}. It may or may not have happened.",
                                 "Look at the account before trying again.") from exc
        if reply.status_code not in (200, 201, 204):
            self._raise(reply, doing)

    # --- reading ----------------------------------------------------------
    def snapshot(self) -> dict:
        self._auth()  # sign in once, before the parallel reads
        raw_users = self._all(f"/users?$select={USER_FIELDS}&$expand=manager($select=userPrincipalName)&$top=100")
        if len(raw_users) > self._s.graph_max_users:
            raise DirectoryError(f"This tenant has {len(raw_users)} users, more than a test tenant should.",
                                 "Connect a separate test tenant. Never use a real organisation.")
        raw_groups = self._all("/groups?$select=id,displayName,description,groupTypes,isAssignableToRole,"
                               "securityEnabled,mailEnabled")
        roles = self._all("/directoryRoles?$select=id,displayName")
        skus = self._all("/subscribedSkus")
        with ThreadPoolExecutor(6) as pool:
            members = list(pool.map(lambda g: self._all(f"/groups/{g['id']}/members?$select=id"), raw_groups))
            owners = list(pool.map(lambda g: self._all(f"/groups/{g['id']}/owners?$select=id"), raw_groups))
            holders = list(pool.map(lambda r: self._all(f"/directoryRoles/{r['id']}/members?$select=id"), roles))

        upn = {u["id"]: u["userPrincipalName"] for u in raw_users}
        sku_name = {s["skuId"]: s["skuPartNumber"] for s in skus}
        admin: dict[str, list[str]] = {}
        in_groups: dict[str, list[str]] = {}
        member_ids = {g["id"]: {m["id"] for m in ms} for g, ms in zip(raw_groups, members)}
        for role, people in zip(roles, holders):
            for person in people:
                # A role can be held by a group; then everyone in that group is an admin.
                for uid in member_ids.get(person["id"], {person["id"]}):
                    admin.setdefault(uid, []).append(role["displayName"])
        groups = []
        for g, own in zip(raw_groups, owners):
            for uid in member_ids[g["id"]]:
                in_groups.setdefault(uid, []).append(g["displayName"])
                if g.get("isAssignableToRole"):
                    admin.setdefault(uid, []).append(f"member of {g['displayName']}")
            mail_only = g.get("mailEnabled") and "Unified" not in (g.get("groupTypes") or [])
            groups.append({
                "id": g["id"], "name": g["displayName"], "description": g.get("description") or "",
                # Unknown groups count as restricted. Mail-enabled ones cannot be edited through Graph.
                "access": "admin" if g.get("isAssignableToRole") or mail_only
                          else self._overlay["groups"].get(g["displayName"], "restricted"),
                "dynamic": "DynamicMembership" in (g.get("groupTypes") or []),
                "owners": [upn[o["id"]] for o in own if o["id"] in upn]})
        names = [g["name"].lower() for g in groups]
        if len(names) != len(set(names)):
            raise DirectoryError("Two groups share the same name, so a plan could mean either one.",
                                 "Rename one of them in the test tenant.")
        self._last = {
            "users": [{
                "id": u["id"], "upn": u["userPrincipalName"], "name": u["displayName"],
                "title": u.get("jobTitle") or "", "dept": u.get("department") or "",
                "manager": (u.get("manager") or {}).get("userPrincipalName"),
                "admin_roles": admin.get(u["id"], []), "enabled": bool(u["accountEnabled"]),
                "synced": bool(u.get("onPremisesSyncEnabled")), "usage_location": u.get("usageLocation"),
                "groups": in_groups.get(u["id"], []),
                "licenses": [sku_name.get(l["skuId"], l["skuId"]) for l in u.get("assignedLicenses", [])],
                "mfa_methods": []} for u in raw_users],
            "groups": groups,
            "licenses": [{
                "id": s["skuId"], "sku": s["skuPartNumber"],
                **self._overlay["licenses"].get(s["skuPartNumber"], {"name": s["skuPartNumber"], "tier": "premium"}),
                "available": max(0, s["prepaidUnits"]["enabled"] - s["consumedUnits"])
                             if s.get("capabilityStatus") == "Enabled" else 0} for s in skus]}
        return self._last

    # --- changing ---------------------------------------------------------
    def apply(self, action: str, user: str, target: str) -> dict:
        users, groups, licenses = index(self._last or self.snapshot())
        account = users.get(user.lower())
        if not account:
            raise DirectoryError(f"No account called {user}")
        uid, name = account["id"], account["name"]

        if action == "reset_password":
            password = temporary_password()
            self._write("PATCH", f"/users/{uid}", "reset the password", {
                "passwordProfile": {"forceChangePasswordNextSignIn": True, "password": password}})
            return result(f"Set a temporary password for {name}; they must change it at next sign-in", secret=password)

        if action == "reset_mfa":
            found = self._all(f"/users/{uid}/authentication/methods")
            removable = [m for m in found if m["@odata.type"] in MFA_PATHS]
            # Phones last, and an alternate mobile before the main one, as Microsoft requires.
            phone_order = {"alternateMobile": 1, "office": 2, "mobile": 3}
            removable.sort(key=lambda m: phone_order.get(m.get("phoneType"), 0))
            for method in removable:
                self._write("DELETE", f"/users/{uid}/authentication/{MFA_PATHS[method['@odata.type']]}/{method['id']}",
                            "remove a sign-in method")
            return result(f"Removed {len(removable)} sign-in method(s) from {name}; "
                          "they register again at next sign-in")

        if action in ("add_to_group", "remove_from_group"):
            group = groups.get(target.lower())
            if not group:
                raise DirectoryError(f"No group called {target}")
            if action == "add_to_group":
                self._write("POST", f"/groups/{group['id']}/members/$ref", "add the member",
                            {"@odata.id": f"{BASE}/directoryObjects/{uid}"})
                return result(f"Added {name} to {group['name']}")
            # Without /$ref this call could delete the person's whole account.
            self._write("DELETE", f"/groups/{group['id']}/members/{uid}/$ref", "remove the member")
            return result(f"Removed {name} from {group['name']}")

        if action in ("assign_license", "remove_license"):
            lic = licenses.get(target.lower())
            if not lic:
                raise DirectoryError(f"No licence called {target}")
            adding = action == "assign_license"
            self._write("POST", f"/users/{uid}/assignLicense", "change the licence", {
                "addLicenses": [{"skuId": lic["id"], "disabledPlans": []}] if adding else [],
                "removeLicenses": [] if adding else [lic["id"]]})
            return result(f"Gave {name} a {lic['name']} licence" if adding
                          else f"Removed the {lic['name']} licence from {name}")
        raise DirectoryError(f"Unknown action {action}")

"""Writes the fictional company (data/directory.json) and the policy overlay for a real test tenant."""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
D = "@fernhill.example"

# login, name, title, department, manager, groups, licences, extras
PEOPLE = """
helen.park|Helen Park|Chief Executive|Leadership||Board-Papers|SPE_E5 Microsoft_365_Copilot|
priya.nair|Priya Nair|Finance Manager|Finance|helen.park|Finance-Team Finance-Reports Board-Papers|SPE_E5|
tom.becker|Tom Becker|Sales Manager|Sales|helen.park|Sales-Team Customer-Contracts VPN-Users|SPE_E3|
grace.obi|Grace Obi|HR Manager|HR|helen.park|HR-Team HR-Confidential Payroll-Data Board-Papers|SPE_E5|
daniel.reyes|Daniel Reyes|Engineering Manager|Engineering|helen.park|Engineering-Team Source-Code-Write VPN-Users|SPE_E3 PROJECTPROFESSIONAL|
lena.fischer|Lena Fischer|Marketing Manager|Marketing|helen.park|Marketing-Team Design-Guild|SPE_E3 Microsoft_365_Copilot|
sofia.marino|Sofia Marino|Operations Manager|Operations|helen.park|Operations-Team Project-Aurora Project-Aurora-Leads|SPE_E3 VISIOCLIENT PROJECTPROFESSIONAL|
omar.haddad|Omar Haddad|IT Manager|IT|helen.park|Tier1-Admins VPN-Users|SPE_E5|admin=Global Administrator
nadia.ali|Nadia Ali|IT Support Analyst|IT|omar.haddad|Helpdesk-Operators VPN-Users|SPE_E3|admin=User Administrator
victor.chen|Victor Chen|Security Engineer|IT|omar.haddad|Tier1-Admins VPN-Users|SPE_E5|admin=Security Administrator
james.wood|James Wood|Accountant|Finance|priya.nair|Finance-Team Finance-Reports VPN-Users|SPE_E3 POWER_BI_PRO|
aisha.khan|Aisha Khan|Payroll Specialist|Finance|priya.nair|Finance-Team Payroll-Data|SPE_E3|
ben.carter|Ben Carter|Financial Analyst|Finance|priya.nair|Finance-Team|SPE_E3 POWER_BI_PRO|
alex.kim|Alex Kim|Account Executive|Sales|tom.becker|Sales-Team Customer-Contracts All-Company-News|SPE_E3|
maria.lopez|Maria Lopez|Account Executive|Sales|tom.becker|Sales-Team VPN-Users|SPE_E3|
ryan.scott|Ryan Scott|Sales Development Rep|Sales|tom.becker|Sales-Team|SPE_E3|
chloe.martin|Chloe Martin|Sales Operations|Sales|tom.becker|Sales-Team Social-Club|SPE_E3|
zara.hussain|Zara Hussain|Sales Development Rep|Sales|tom.becker|||nocountry
emma.jones|Emma Jones|Content Lead|Marketing|lena.fischer|Marketing-Team Design-Guild Project-Aurora|SPE_E3|
alex.kim2|Alex Kim|Graphic Designer|Marketing|lena.fischer|Marketing-Team Design-Guild|SPE_E3|
sam.patel|Sam Patel|Senior Developer|Engineering|daniel.reyes|Engineering-Team Source-Code-Write VPN-Users|SPE_E3|
yuki.tanaka|Yuki Tanaka|Systems Architect|Engineering|daniel.reyes|Engineering-Team Source-Code-Write Project-Aurora|SPE_E3 VISIOCLIENT|
noah.williams|Noah Williams|Junior Developer|Engineering|daniel.reyes|Engineering-Team||
fatima.zahra|Fatima Zahra|Contract Developer|Engineering|daniel.reyes|Engineering-Team||nocountry contractor
liam.murphy|Liam Murphy|Test Engineer|Engineering|daniel.reyes|Engineering-Team VPN-Users Social-Club|SPE_E3|
olivia.brown|Olivia Brown|HR Advisor|HR|grace.obi|HR-Team HR-Confidential|SPE_E3|
ethan.clark|Ethan Clark|Recruiter|HR|grace.obi|HR-Team|SPE_E3|
sam.taylor|Sam Taylor|Logistics Coordinator|Operations|sofia.marino|Operations-Team Project-Aurora|SPE_E3|
diego.santos|Diego Santos|Warehouse Lead|Operations|sofia.marino|Operations-Team|SPE_E3|synced
ingrid.larsen|Ingrid Larsen|Facilities Coordinator|Operations|sofia.marino|Operations-Team VPN-Users|SPE_E3|synced
marcus.lee|Marcus Lee|Inventory Analyst|Operations|sofia.marino|Operations-Team|SPE_E3|disabled
""".strip().splitlines()

# name, access, owner, description, dynamic
GROUPS = """
All-Company-News|open|grace.obi|Company announcements by email|
Social-Club|open|chloe.martin|Social events and clubs|
Sales-Team|open|tom.becker|Shared space for Sales|
Marketing-Team|open|lena.fischer|Shared space for Marketing|
Engineering-Team|open|daniel.reyes|Shared space for Engineering|
Operations-Team|open|sofia.marino|Shared space for Operations|
Finance-Team|open|priya.nair|Shared space for Finance, no sensitive files|
HR-Team|open|grace.obi|Shared space for HR, no sensitive files|
Design-Guild|open|emma.jones|Design community and brand templates|
Project-Aurora|open|sofia.marino|Working group for the Aurora warehouse project|
Project-Aurora-Leads|restricted|sofia.marino|Budget and supplier decisions for Aurora|
Finance-Reports|restricted|priya.nair|Monthly accounts and forecasts|
Payroll-Data|restricted|grace.obi|Salary and bank details|
HR-Confidential|restricted|grace.obi|Employee case files|
Source-Code-Write|restricted|daniel.reyes|Permission to change product source code|
Customer-Contracts|restricted|tom.becker|Signed customer contracts and pricing|
VPN-Users|restricted|omar.haddad|Remote access to the office network|
Board-Papers|restricted|helen.park|Board meeting papers|
Helpdesk-Operators|admin|omar.haddad|Gives the holder password reset rights over staff|
Tier1-Admins|admin|omar.haddad|Gives the holder server administrator rights|
All-Employees|open|grace.obi|Every permanent employee, filled in automatically|dynamic
All-Contractors|open|grace.obi|Every contractor, filled in automatically|dynamic
""".strip().splitlines()

LICENSES = """
SPE_E3|Microsoft 365 E3|standard|5
SPE_E5|Microsoft 365 E5|premium|2
POWER_BI_PRO|Power BI Pro|standard|4
VISIOCLIENT|Visio Plan 2|premium|3
PROJECTPROFESSIONAL|Project Plan 3|premium|0
Microsoft_365_Copilot|Microsoft 365 Copilot|premium|0
""".strip().splitlines()


def build() -> dict:
    users, groups, licenses = [], [], []
    for line in PEOPLE:
        login, name, title, dept, manager, member, held, extra = line.split("|")
        enabled = "disabled" not in extra
        auto = [] if not enabled else ["All-Contractors" if "contractor" in extra else "All-Employees"]
        users.append({
            "upn": login + D, "name": name, "title": title, "dept": dept, "manager": manager + D if manager else None,
            "admin_roles": [extra.removeprefix("admin=")] if extra.startswith("admin=") else [],
            "enabled": enabled, "synced": "synced" in extra,
            "usage_location": None if "nocountry" in extra else "GB",
            "groups": member.split() + auto, "licenses": held.split(),
            "mfa_methods": ["Microsoft Authenticator", "Phone"]})
    for line in GROUPS:
        name, access, owner, description, dynamic = line.split("|")
        groups.append({"name": name, "description": description, "access": access,
                       "dynamic": bool(dynamic), "owners": [owner + D]})
    for line in LICENSES:
        sku, name, tier, free = line.split("|")
        licenses.append({"sku": sku, "name": name, "tier": tier, "available": int(free)})
    return {"company": "Fernhill Labs (fictional)", "users": users, "groups": groups, "licenses": licenses}


if __name__ == "__main__":
    data = build()
    (DATA / "directory.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    overlay = {
        "note": "Facts a real tenant does not store. Groups missing here count as restricted; licences as premium.",
        "groups": {g["name"]: g["access"] for g in data["groups"]},
        "licenses": {l["sku"]: {"name": l["name"], "tier": l["tier"]} for l in data["licenses"]}}
    (DATA / "tenant_policy.json").write_text(json.dumps(overlay, indent=1), encoding="utf-8")
    print(f"{len(data['users'])} people, {len(data['groups'])} groups, {len(data['licenses'])} licences")

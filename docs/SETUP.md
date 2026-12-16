# Setup

## What you need

| What | Needed for | Cost |
|---|---|---|
| Python 3.13 | Running the app | Free |
| Gemini key | AI plans and the main score | Free, no card |
| Groq key | Backup AI and the second score | Free, no card |
| Microsoft test tenant, with an app ID, tenant ID and secret | Changing real test accounts | Free, but Azure asks for a card |
| Approver codes and two random secrets, which you make up | Test tenant mode. Approver codes also help on a public site | Free |
| GitHub and Render accounts | Putting it online | Free |
| Node 22 | Only for editing the interface in `web/` | Free |

With only Python, the app already runs in demo mode.

Do part 1 to measure the AI. Part 2 is only for running against a real Microsoft test tenant.

Put every key in a file called `.env` (copy `.env.example`). Never paste keys into a chat or commit them.

## 1. Free AI keys (about 5 minutes)

1. **Gemini:** create a key at https://aistudio.google.com/apikey and set `GEMINI_API_KEY`. AI Studio also shows your daily limit.
2. **Groq:** create a key at https://console.groq.com/keys and set `GROQ_API_KEY`.
3. Check both:

```powershell
python cli.py check
```

4. Score them. Nothing is carried out in the directory:

```powershell
python cli.py shadow --provider gemini
```

```powershell
python cli.py shadow --provider groq
```

Groq's free plan allows about 100 requests a day, so 150 tickets takes two or three days. The run saves as it goes. When it stops at the limit, run the same command the next day and it continues.

5. Check the labels on the **Label review** page. A score is agreement with a human only once a person has confirmed the answers.

Only adjust the prompt using the 30 development tickets (`--split dev`). Tuning it on the other 120 would make the score meaningless.

## 2. Microsoft test tenant (about 45 minutes)

Use a tenant with no real people in it. The app refuses tenants with more than 100 users.

**Get a tenant.** The Microsoft 365 developer sandbox is now limited to Visual Studio subscribers, partners and some support customers. Otherwise, an Azure free account comes with a directory. It asks for a card to confirm who you are.

**Add the fictional staff.** This runs as you, so the app itself never needs the right to create people. It shows the tenant and asks before it changes anything.

```powershell
Install-Module Microsoft.Graph.Authentication -Scope CurrentUser
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\seed_tenant.ps1 -Domain yourtenant.onmicrosoft.com
```

**Register the app** in the Entra admin centre:

1. Go to App registrations, New registration. Name it Countersign and choose this directory only.
2. Go to API permissions, Microsoft Graph, **Application permissions**, and add:

| Permission | Why |
|---|---|
| `Directory.Read.All` | Look up people, groups, admin roles and licences |
| `User-PasswordProfile.ReadWrite.All` | Reset passwords |
| `UserAuthenticationMethod.ReadWrite.All` | Reset MFA |
| `GroupMember.ReadWrite.All` | Change group membership |
| `LicenseAssignment.ReadWrite.All` | Change licences |

3. Select **Grant admin consent**.
4. Go to Certificates & secrets, create a client secret with a short life, and copy its value.

Do not give the app an admin role. Without one, Microsoft should also refuse resets on administrators, which backs up this app's own rule.

**Fill in `.env`:** set `DIRECTORY_MODE=graph`, the three `GRAPH_` values, `APPROVERS`, `SESSION_SECRET` and `TICKET_API_TOKEN`. Leave `GRAPH_WRITES_ENABLED=false`. This makes a random secret:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

**Try it read-only first.** Start the app, sign in with your approver code, and send a ticket. Run this in the same window after setting `$token` to your `TICKET_API_TOKEN`:

```powershell
Invoke-RestMethod http://localhost:8010/api/tickets -Method Post -ContentType application/json -Headers @{ "X-Ticket-Token" = $token } -Body '{"requester":"alex.kim@yourtenant.onmicrosoft.com","subject":"Social club","body":"Please add me to Social-Club.","identity_verified":true}'
```

When the plan looks right, set `GRAPH_WRITES_ENABLED=true`, restart and approve it. Then confirm the change in the Entra admin centre.

**What a free tenant cannot show:** licence changes need a licence in the tenant, such as a Microsoft 365 trial. Self-filling groups and groups that can hold admin roles need Entra ID P1. MFA resets only do something after a test user has registered a method.

`data/tenant_policy.json` says which groups are open, restricted or admin. Any group missing from it counts as restricted, and any licence missing from it counts as needing approval.

## 3. Changing the interface (optional)

```powershell
npm --prefix web install
```

```powershell
npm --prefix web run build
```

The build replaces `app/static`. Refresh the page to see the change.

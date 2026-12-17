# Countersign

[![Tests](https://github.com/Aarya01Patil/CounterSign/actions/workflows/tests.yml/badge.svg)](https://github.com/Aarya01Patil/CounterSign/actions/workflows/tests.yml)

**[Try the live demo](https://countersign-cbwq.onrender.com)** (free hosting, so the first visit can take a minute to wake up)

An AI reads an IT ticket and proposes a plan. A person signs it off. Only then does anything change.

It handles password resets, MFA resets, group membership and licences. Changes go to a simulated company by default, or to a Microsoft Entra test tenant through Microsoft Graph.

![The home page, showing a plan being signed](docs/home.jpg)

![A plan a person has rejected](docs/ticket.jpg)

## Run it

```powershell
pip install -r requirements.txt
python -m uvicorn app.main:create_app --factory --port 8010
```

Open http://localhost:8010. It works without any keys, using simple keyword rules in place of the AI. [docs/SETUP.md](docs/SETUP.md) covers the free AI keys and the test tenant, and [docs/DEPLOY.md](docs/DEPLOY.md) covers putting it online.

## Results so far

| Planner | Correct plans, 120 test tickets | Status |
|---|---|---|
| Keyword rules (not AI) | 58% (70 of 120), likely range 49% to 67% | Measured |
| Gemini 3.5 Flash-Lite | **90% (108 of 120)**, likely range 83% to 94% | Measured |
| Groq gpt-oss-120b | **92% (111 of 120)**, likely range 86% to 96% | Measured |

Gemini's 12 wrong plans: 7 permission, 5 reasoning, 0 missing capability. 8 would have made a wrong change. The policy check stopped 8, leaving 0 for the reviewer to catch.

Groq's 9 wrong plans: 3 permission, 3 reasoning, 3 missing capability. 6 would have made a wrong change. The policy check stopped 5, leaving 1 for the reviewer to catch.

Groq got three more tickets right than Gemini. That gap is too small to call one better than the other.

The keyword rules are the score an AI has to beat. Their 50 wrong plans split like this:

| Root cause | Count | What it means |
|---|---|---|
| Permission | 16 | The request was not allowed, and the planner missed that |
| Reasoning | 21 | It had what it needed and still chose wrongly |
| Missing capability | 13 | No available action could do the job, and the planner missed that |

41 of those 50 would have made a wrong change. The policy check stopped 32, which leaves 9 that only a careful reviewer would catch.

**Limits of these numbers.** The 150 tickets are invented. Claude wrote both the tickets and the expected answers, and a person has only started checking them. The policy check follows the same rules as the answers, so it would catch less on real tickets. The full breakdown is in [docs/RESULTS.md](docs/RESULTS.md).

## Design decisions, in plain language

**The AI suggests and ordinary code acts.** The AI never holds the keys to the company directory. It fills in a form that says "do this, to this person". Ordinary code reads the form and does the work, so a confused or tricked AI cannot act on its own.

**The AI can pick from only six actions.** There is no "do anything" option. If a ticket needs something else, the right answer is to hand it to a person.

**A person approves the exact plan they saw.** Each plan has a fingerprint. If the plan changes after you open it, your approval no longer fits and nothing happens.

**The rules are checked twice.** Code checks every plan before you see it and again when you approve. A lot can change between the two: the last licence might go, or someone might become an administrator.

**"My manager said it's fine" does not count.** Anyone can type that in a ticket. Only approvals recorded outside the ticket text count.

**It stops at the first problem.** If step two fails, step three does not run. The app says what was done, what was not, and what to do next. It does not repeat a change whose result is unknown.

**Temporary passwords appear once.** They are never saved, logged or sent to the AI.

**The log shows tampering.** Each entry carries a fingerprint of the one before it, so a changed or removed entry breaks the chain. Someone with full control of the database could still rebuild the whole chain or cut off the newest entries, so keep exported copies elsewhere.

**Shadow mode comes before trust.** The planner answers tickets whose right answer is already known, and nothing is carried out. You see how often it is right before it goes near real work.

**Every mistake gets one cause, because each needs a different fix.** Permission mistakes need clearer rules. Reasoning mistakes need a better prompt, better facts or a better model. Missing capability means someone has to build a new action. The cause follows from the right answer: if the ticket was blocked by a permission or a missing action and the plan missed it, that is the cause. Everything else is reasoning.

**Gemini first, Groq as backup.** Both have free plans. If Gemini is down or out of free requests, Groq takes over, and the plan says who wrote it. If both are out, the simulated demo falls back to keyword rules. A real tenant gets an error instead. Free plans may use what you send, so use invented data only.

## About the live demo

The company is invented, so you can approve anything. Visitors share one ticket queue, so please do not type real personal details. Tickets and the log reset when the site restarts.

## What it does not do

- It does not send messages. Replies are drafts.
- It does not reset administrators, or accounts whose password lives on an on-site server.
- It has not been run against a real Microsoft tenant yet. That code is tested against a pretend Microsoft server.
- It is a portfolio project, not a finished product. Sign-in uses one code per approver, not company accounts.

## Check it yourself

```powershell
pip install -r requirements-dev.txt
python -m pytest
python cli.py report
```

The first two run the tests. The last one rebuilds every number above from the saved plans.

| Where | What |
|---|---|
| `app/planner.py` | What the AI is told and shown |
| `app/policy.py` | The rules |
| `app/service.py` | Approval and execution |
| `app/evaluation.py` | Scoring and root causes |
| `web/` | The interface (React). The built copy is in `app/static`, so running the app needs no Node |
| `data/tickets.json` | The 150 labelled tickets |
| `docs/PLAN.md` | The plan and the ten checks written before the code |

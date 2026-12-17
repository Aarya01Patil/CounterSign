# Deploy

Live at https://countersign-cbwq.onrender.com, on Render's free plan. Every push to `main` updates it.

**Put the simulated version online, not the one connected to a tenant.** Visitors can try everything and nothing real can change. Keep tenant mode on your own computer.

GitHub builds and starts the container on every push, as an automatic check.

## Render (free)

1. Put the project in a GitHub repository. `.gitignore` already leaves out `.env`.
2. In Render, choose New, Blueprint, and pick the repository.
3. Paste the two AI keys when asked. The other two settings are optional and can be added later under Environment:

| Setting | Value |
|---|---|
| `GEMINI_API_KEY`, `GROQ_API_KEY` | Your keys, or blank to show the keyword rules |
| `APPROVERS` | Such as `guest:a-long-shared-code`. Blank lets anyone approve simulated plans |
| `DATABASE_URL` | Blank, or a free Postgres address (Neon, for example) |

## Good to know

- Free Render services sleep when idle, so the first visit can be slow.
- The free disk is wiped on every restart. Without `DATABASE_URL`, tickets and the audit log start again each time. Postgres support is written but untested.
- With no `APPROVERS`, visitors share one queue and can use up your daily AI requests. `DAILY_CALL_LIMIT` caps that, and the demo then uses keyword rules.
- Run one copy only. Approvals are coordinated inside a single process.
- Commit the `results/` folder after scoring, so the Shadow mode page shows your numbers.
- Any host that runs a Docker container works. It listens on `PORT`.

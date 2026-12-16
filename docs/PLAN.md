# Project plan

## Goal

An IT ticket arrives. An AI model writes a step plan. A person approves or rejects it.
Only then does ordinary code carry it out in a Microsoft Entra test tenant, recording every step.
A separate shadow mode compares plans with a correct-answer label and never executes anything.

## Flow

```
ticket -> look up facts -> AI writes plan -> schema check -> policy check -> HUMAN -> policy check again -> execute -> verify -> audit log
                                   \-> shadow mode: compare with label, classify the mistake, never execute
```

## What counts as done (written before the code)

| # | Check | How it is tested |
|---|---|---|
| 1 | Nothing changes without a human approval of that exact plan | automated test |
| 2 | Policy is enforced by code, even when the model ignores its instructions | automated test with a hostile plan |
| 3 | Approving twice executes once | automated test |
| 4 | A failed step stops the rest, and the log says where | automated test |
| 5 | Temporary passwords never reach the log, database or model | automated test with a sentinel value |
| 6 | Editing an old log entry is detectable | automated test |
| 7 | Shadow mode makes zero directory changes | automated test |
| 8 | Every wrong plan gets exactly one root cause | automated test |
| 9 | Provider outages and daily limits pause a run and never count as wrong answers | automated test |
| 10 | Every published number can be regenerated from saved plans | `python cli.py report` |

## Where the ECC skills were applied

| Skill | What it changed |
|---|---|
| agent-harness-construction | Six narrow, typed actions; every action returns status, summary and next action; explicit stop condition |
| eval-harness | Success criteria above came first; code grades the plans; dev/test split stops the prompt being tuned on the scored tickets |
| cost-aware-llm-pipeline | One model call per ticket; retries only for temporary faults; daily budget; token tracking |
| agent-security-hardening | Ticket text treated as untrusted; checks repeated at the moment of action; fail closed; secrets kept out of logs |
| fastapi-patterns | App factory, typed request bodies, dependency-based sign-in |
| frontend-design-direction | One clear visual idea (a work permit that gets signed), designed states for empty, error and loading |

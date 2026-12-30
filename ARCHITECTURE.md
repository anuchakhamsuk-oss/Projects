# Architecture

One Python process on the owner's PC does everything. The dashboard is static files it serves; the desktop app is a window onto the same address. Closing either does not stop the work.

```
Browser or Tauri window ── HTTP + WebSocket on 127.0.0.1:8765 ──┐
                                                                │
Task Scheduler (at sign-in) → supervise → serve ── FastAPI ─────┤
                              restarts     │                    │
                              after crash  ├─ worker threads ───┼── SQLite (WAL) + media files
                                           ├─ APScheduler ──────┤
                                           └─ FFmpeg, connectors, feeds
```

| Folder | Role |
|---|---|
| `backend/revenue_os/core` | Database sessions, migrations, job queue, workers, approvals, audit chain, secrets, budget, sign-in, backups, input safety |
| `backend/revenue_os/business` | Ledger, accounts, content and rendering, publishing, CRM, commerce, radar, CSV imports, demo data |
| `backend/revenue_os/engines` | Decision engine, experiments, weekly planner and "do next" |
| `backend/revenue_os/connectors` | Official platform APIs behind one interface |
| `backend/revenue_os/api` | HTTP routes. `system.py` runs the machine, `business.py` runs the business |
| `backend/revenue_os/mcp_server.py` | Started by an AI assistant; passes calls to `api/assistant.py`, which holds the full list of allowed tools |
| `frontend/src/screens` | The 16 screens. `ui` holds shared parts, `lib` data, dates, money and language |
| `frontend/src-tauri` | Optional desktop window |
| `scripts/windows` | Install, start, stop, backup, restore, uninstall |

## How work runs

Every background task is a row in `jobs`, claimed by one worker in a transaction. A dedupe key stops the same task from queueing twice. Heavy work (`gpu`) runs one at a time and waits while CPU or memory is above its limit. After a crash, unfinished jobs return to the queue; jobs that must not repeat, such as posting, stop and ask the owner instead.

## How a post happens

script → quality check → render → owner queues it for chosen accounts → approval holding the exact title, caption and account → scheduled job → live identity check → one upload → `published`, `failed`, or `needs_check` when the answer was lost. Platforms without a usable API end in a prepared folder.

## How a decision happens

measure posts at about day 7 → compare groups with enough evidence (Welch's test on log views, shrunken averages) → change one bounded value → record what, why, evidence, expected result and undo rule → review after 14 days → keep or undo. Comparisons are observational and labelled so; the Experiment Lab is for controlled tests.

## Data

One SQLite database holds real and example rows, separated by `is_demo` and an automatic session filter. Secrets and media live outside it. Money is integer satang.

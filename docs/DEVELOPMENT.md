# Development

Needs Python 3.11+, Node 20+, and FFmpeg with libass.

```bash
cd backend && python -m venv .venv && .venv/bin/pip install -e ".[dev]"      # Windows: .venv\Scripts\pip
cd ../frontend && npm ci && npm run build                                     # writes backend/revenue_os/web
cd ../backend && REVENUE_OS_DATA_DIR=/tmp/ros .venv/bin/python -m revenue_os serve   # http://127.0.0.1:8765
```

For live reload, run `npm run dev` beside the backend and set `REVENUE_OS_DEV_ORIGIN` to the address Vite prints.

| Check | Command | Where |
|---|---|---|
| Lint and backend tests | `ruff check .` and `pytest` | `backend` |
| Types and unit tests | `npm run typecheck` and `npm test` | `frontend` |
| Browser test on the real backend | `npm run build && npm run e2e` | `frontend` |

The browser test starts its own backend on port 8799 with a temporary data folder. Windows install, restart and uninstall are exercised by the `windows-install` job in `.github/workflows/ci.yml`.

## Rules the code relies on

- Money is integer satang. Times are UTC in the database; a business day is a Bangkok day.
- Every business table has `is_demo`. Sessions filter on it automatically (`core/db.py`); the header `x-dataset: demo` selects the example data.
- Background work is a function registered with `@job(...)`. It must be safe to run twice, or be marked `safe_to_repeat=False` with `max_attempts=1`.
- Anything public, costly or hard to undo goes through `core/approvals.py`.
- Text shown to the owner exists in English and Thai: `t('English', 'ไทย')` in the dashboard, `{"en", "th"}` from the backend.
- Database changes are new Alembic revisions in `revenue_os/migrations/versions`. Never edit a released one. A copy of the database is made before upgrades.

## Add a platform connector

Subclass `Connector` in `connectors/platforms.py`: `identity` must return the platform's own account ID, `publish` must send the one public request through `_commit` so that a lost answer is not retried. Add the OAuth entry in `business/oauth.py` and mocked tests beside the YouTube ones.

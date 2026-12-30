# Continue here

Branch: `claude/zen-mccarthy-ulnhiz`. Read `PROGRESS.md` for the state, `TASKS.md` for the order of work, `docs/DEVELOPMENT.md` for commands.

## Next step
1. Open the latest CI run and read each job. If jobs are still queued without a runner, the repository owner should look at the Actions settings and usage of the account.
2. Fix failures in `windows-latest` and `windows-install` first: they are the only evidence about Windows.
3. Then test on the owner's PC with `docs/INSTALL_WINDOWS.md`.

## Before every commit
`ruff check .` and `pytest` in `backend`; `npm run typecheck`, `npm test`, `npm run build`, `npm run e2e` in `frontend`. Check the staged changes for names, emails, IDs and keys: the repository is public. Update `PROGRESS.md`, `TASKS.md`, `BUGS.md` and `CHANGELOG.md` when they change.

## Easy to get wrong
- The dashboard must be built before the backend can serve it; `backend/revenue_os/web` is not in git.
- Queries need the session from `db.session(demo=...)`, or example and real data mix.
- Migration `0001` is released. Add new revisions.
- The font name in `business/media.py` must equal the name inside the font file.
- Do not install another Playwright browser version than the one `package-lock.json` pins.

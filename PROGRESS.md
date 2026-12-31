# Progress

Last updated 30 December 2026.

## Built
All 16 screens, the backend behind them, the video renderer, the background workers and the Windows scripts described in `ARCHITECTURE.md`.

## Checked on Linux
| Check | Result |
|---|---|
| Backend tests | 85 passed |
| Dashboard unit tests | 11 passed |
| Browser test with the real backend, workers and FFmpeg | 10 passed: sign-in, AI assistant, money, import, lead to proposal, video to approved post package, emergency stop, example data isolation, every screen at desktop and phone width, both languages |
| Kill and restart of the backend under the supervisor | Passed |
| A rendered Thai video, looked at by eye | Text correct, bundled font used |

## Not checked
- GitHub Actions passes on Linux and Windows (30 December 2026), including the full Windows install, crash restart, backup, restore, upgrade and uninstall.
- Everything under *Untested* in `BUGS.md`, including most of Windows and any live platform account. The install completed and the dashboard opened on one real Windows PC.

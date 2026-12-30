# Revenue OS

A business operating system that runs on your own Windows PC. It keeps the money ledger, manages many social accounts, turns facts into scripts and videos, finds and follows up customers, tracks affiliate, digital and shop sales, and adjusts small settings when your own numbers support it.

ระบบปฏิบัติการธุรกิจที่ทำงานในคอมพิวเตอร์ของคุณเอง ดูแลรายรับรายจ่าย หลายบัญชีโซเชียล วิดีโอ ลูกค้า และยอดขายในที่เดียว ไม่มีค่ารายเดือน

- **Local.** One process on `127.0.0.1`. No cloud service, subscription or paid API is needed.
- **Asks first.** Posting, spending and larger changes wait for your approval. The paid-API budget starts at 0 THB.
- **Honest numbers.** Example data lives in a separate dataset and is always labelled. Goals of 10k, 30k, 100k and 300k THB a month are targets, not promises.

## Start

| You want to | Read |
|---|---|
| Install on Windows / ติดตั้งบน Windows | [docs/INSTALL_WINDOWS.md](docs/INSTALL_WINDOWS.md) |
| Use it day to day / วิธีใช้งาน | [docs/USER_GUIDE.md](docs/USER_GUIDE.md) |
| Connect YouTube, Facebook, Pinterest, Instagram | [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md) |
| Understand what is protected | [docs/SECURITY.md](docs/SECURITY.md) |
| Change the code | [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md), [ARCHITECTURE.md](ARCHITECTURE.md) |
| Continue the project | [HANDOFF.md](HANDOFF.md) |

## What has been tested

The backend, workers, video renderer and dashboard are tested on Linux. **On Windows, only the install and the first screen have been seen working, on one PC; AMD rendering is untested**, and no live platform account has been connected: those connectors are tested against mocked answers. See [PROGRESS.md](PROGRESS.md) for the exact state and [BUGS.md](BUGS.md) for known gaps.

# Security

## What is protected, and how

| Risk | Protection |
|---|---|
| Someone on the network opens the app | It listens on `127.0.0.1` only; this cannot be changed by a setting |
| A website you visit calls the app | Host and origin checks, a required custom header on every change, strict same-site cookie |
| Guessing the password | scrypt hash, at least 10 characters, growing delay after failures |
| Leaked tokens | Windows Credential Manager, or an AES-GCM file elsewhere. Never in the database, logs, API answers or backups |
| Posting to the wrong account | Accounts are identified by platform ID. The post keeps the expected ID, and the live login is checked again right before posting |
| Posting twice | One job per post, never repeated automatically. A lost answer becomes "needs check" for you to look at |
| Approval of one thing, execution of another | The approved request is stored and hashed; a changed post is refused |
| Unplanned spending | Monthly limit, 0 THB by default. Raising it needs the password |
| Hidden instructions in feeds, imports or AI answers | Outside text is data only. It is never run, and scripts containing such phrases fail the quality check |
| A feed address pointing inside your network | Private and local addresses are refused, also after redirects |
| Quiet edits to history | Each audit entry is chained to the one before it. **System health > check** verifies the chain |
| The decision engine going too far | It can write only posting hours, topic and format mix, account share, business priority and affiliate status, within fixed limits. It has no path to code, permissions, money or publishing |
| An AI assistant doing too much | It has its own token that opens only a short list of tools. Posting always waits for you, even on accounts set to post automatically |
| A video changed after you approved it | A video cannot be edited or replaced while a post of it is waiting or scheduled |

## Stop everything

The red **Stop** button cancels running work and blocks new work, including posting, until you clear it. It survives a restart.

## What it does not protect against

- Someone signed in to your Windows user account. They can read your files and saved credentials.
- A coding assistant that you let run any command on this PC. The limits above cover its Revenue OS tools, not its own terminal. Keep its permission prompts on.
- A stolen, unencrypted disk. Turn on BitLocker or device encryption.
- Loss of the PC. Backups are on the same disk: copy `%LOCALAPPDATA%\RevenueOS\backups` elsewhere. Media files and tokens are not in the backup.
- The audit chain shows that history was altered; it cannot prevent it.
- The desktop installer is not signed, so SmartScreen may warn.

## For contributors

This repository is public. Never commit credentials, account IDs, customer data, databases or exports. Tests use made-up data. Report a problem privately to the repository owner rather than in a public issue.

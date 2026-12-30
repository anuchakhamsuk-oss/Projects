# Decisions

| Decision | Why | Cost accepted |
|---|---|---|
| One process with threads, no separate worker service | Simple to install and restart on a 16 GB PC | Heavy Python work shares one process; rendering runs in FFmpeg outside it |
| SQLite in WAL mode | No server, one file to back up | One writer at a time, enough for one owner |
| Start at sign-in through Task Scheduler, not a Windows service | No administrator rights, and it can reach the owner's Credential Manager | Does not run before sign-in |
| Dashboard served by the backend; Tauri only opens it | Works without the desktop app, one build | The desktop app needs the backend installed |
| Scripts from templates and the owner's facts | Zero cost, nothing invented | Plainer writing than a language model; an AI chat can be used by copy and paste |
| Assisted posting where the API is closed, paid or needs review | Works for every platform on day one without breaking rules | A few clicks per post |
| Posting is never retried automatically after a lost answer | A duplicate public post is worse than a delay | The owner checks once |
| Approvals store and hash the exact request | What was approved is what happens | Editing a queued post means queueing it again |
| Example data in the same database behind a flag | One code path, real screens | Every query must go through the filtered session |
| Decision engine limited to a short list of fields | Safe to leave on | Larger ideas arrive as proposals |
| AI assistants connect through local MCP only | No public address, no keys in their settings files, one list of tools for every assistant | Cloud assistants such as Grok Bot cannot connect |
| Paid API budget 0 THB, raised only with the password | The project must cost nothing | |

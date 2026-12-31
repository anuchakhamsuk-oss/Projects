# Known gaps and bugs

## Untested
- On Windows, only the install and the first dashboard screen have been seen working on one PC (PowerShell 5.1). GitHub's Windows runner also passes install, restart after a kill, backup, restore, upgrade and uninstall. Not yet seen: start at sign-in after a reboot, WebView2, AMD encoding (`h264_amf`) and Windows speech
- Any live platform account, live OpenStreetMap search and live trend feeds; all are tested with mocked answers
- MCP was tested with the official MCP client and `claude mcp add`; no live conversation in Claude Code, Codex or Grok yet
- Long runs of days or weeks, and databases with years of data

## Limits by design
- Instagram, TikTok, LinkedIn, Shopee and Pinterest video are posted by hand from a prepared folder
- Digital orders are delivered by hand from a prepared package
- Backups hold the database only, not media or tokens
- The desktop installer is unsigned

## Fixed, worth remembering
- Video text ran past the right edge and broke Thai phrases mid-word, because letter widths were guessed. They are now read from the font, and `pythainlp` (offline, Apache 2.0) finds the words.
- The Windows installer could not find Python when the Windows user name is in Thai: PowerShell decoded the path with the wrong code page. Seen on the first real PC. The path is now passed as base64.
- Videos used a system font instead of the bundled Thai one because the family name was wrong; text was also 40% too small. A test now compares the name with the font file.
- Accounts and Revenue showed different 30-day totals because one counted 31 days.
- "Queue posts" showed an empty list when no account allowed posting; it now says so and links to the setting.

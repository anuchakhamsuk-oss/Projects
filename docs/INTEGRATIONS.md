# Connecting platforms

Every account can be registered, planned for and tracked without connecting anything. Connecting adds posting and statistics through the platform's official API.

| Platform | Posting | Statistics | Needs your own developer app |
|---|---|---|---|
| YouTube | API, after your approval | Subscribers, views, likes, comments | Yes |
| Facebook Page | API, after your approval | Followers, post numbers | Yes |
| Pinterest | Image pins by API; video pins by hand | Followers, monthly views | Yes |
| Instagram | By hand | Followers, likes, comments | Yes |
| TikTok, LinkedIn, Shopee | By hand | Typed in or CSV | No connection offered |

**"By hand"** means the app prepares a folder with the video, cover, caption and the exact account name. You post it, then press *It is posted*. Instagram is by hand because its API fetches media from a public web address, and this app is only reachable from your own computer. TikTok, LinkedIn and Shopee need partner or product approval that an individual app does not have by default.

Click rate and average watch time for YouTube come from YouTube Studio: type them in or import a CSV. The app does not request the extra Analytics permission.

## Set up an app

1. In **Settings > Connections**, copy the redirect address. It looks like `http://127.0.0.1:8765/api/oauth/callback`.
2. Create an app on the platform's developer site and add that address as an allowed redirect.
3. Enter the client ID and secret in **Settings > Connections**. The secret goes to Windows Credential Manager, never to the database or GitHub.
4. Open an account in **Accounts** and press **Connect**. Sign in on the platform's own page.

The app then checks that the login belongs to that exact channel or page. If it does not, the connection is refused. The same check runs again before every post.

| Platform | Developer site | Permissions requested |
|---|---|---|
| YouTube | console.cloud.google.com, enable *YouTube Data API v3*, OAuth client | `youtube.readonly`, `youtube.upload` |
| Facebook, Instagram | developers.facebook.com | `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `read_insights`; for Instagram `instagram_basic`, `instagram_manage_insights` |
| Pinterest | developers.pinterest.com | `user_accounts:read`, `boards:read`, `pins:read`, `pins:write` |

## Platform rules worth knowing

Looked up through web search on 30 December 2026. Platforms change these, so check the linked page if something behaves differently.

- **Google sign-in lasts 7 days while your app's status is "Testing".** Set it to "In production", then connect once more. ([Google OAuth](https://developers.google.com/identity/protocols/oauth2))
- **YouTube allows 100 API uploads a day per project by default.** Uploads from unaudited projects used to be locked to private; the revision history says this ended on 2 November 2026. If a video is still not public after an upload, the app raises an alert. ([revision history](https://developers.google.com/youtube/data/revision_history))
- **Pinterest trial access makes pins only you can see.** Ask for Standard access before relying on it. ([access tiers](https://developers.pinterest.com/docs/key-concepts/access-tiers/))
- **Facebook calls use Graph API v23.0**, listed as available until 8 October 2027. Raise the version before then. ([versions](https://developers.facebook.com/docs/graph-api/changelog/versions))

## AI assistants (Claude Code, ChatGPT, Grok)

Assistants on this PC can use Revenue OS through MCP, a standard way for AI apps to use tools. It is optional and uses the assistant's own plan; Revenue OS pays nothing.

1. **Settings > Connections > Connect assistant**: choose the assistant and what it may do, and enter your password.
2. Copy the command shown, run it once in PowerShell, and restart the assistant.
3. Ask, for example: *"Look at Revenue OS and draft three videos for my cooking channel."*

| Assistant | Works from this PC | How |
|---|---|---|
| Claude Code | Yes | `claude mcp add` |
| ChatGPT desktop app, Codex | Yes, they share settings | `codex mcp add`, or the app's **Settings > MCP servers** |
| Grok Build | Yes | `grok mcp add` |
| Another app that starts local MCP servers | Yes | Use the command shown as its start command |
| Grok Bot, Grok and ChatGPT on the web | No | They run in the cloud and cannot reach this PC. It would take a public address for the app, which it does not offer |

| An assistant can | An assistant cannot |
|---|---|
| Read income, accounts, results, decisions and ideas | Approve anything, or post |
| Draft videos and scripts, start a render | Spend money or change settings |
| Add customers and ideas it found | See phone numbers, emails, contact names or notes |
| Ask you to approve a post; pause the automation | Resume the automation or lift a stop |

What an assistant reads is sent to the company that runs it. Everything it changes is in **Activity history** under its name. Remove it on the same screen to cut it off at once.

Grok Build also reads Claude Code's settings. Connect it separately so its work is recorded under its own name.

Sources: [Codex](https://learn.chatgpt.com/docs/extend/mcp), [Grok Build](https://docs.x.ai/build/features/mcp-servers), [Grok connectors](https://docs.x.ai/grok/connectors/custom-mcp-tunneling), [Grok Bot (third-party guide)](https://composio.dev/content/how-to-add-mcp-servers-to-grok-bot), read on 30 December 2026.

## Your existing video tools

**Settings > Connections > Existing video tools** registers a program already on your PC. It is started from a video in the Content factory with the script as input and must write a video file. Finished videos can also be dropped into the inbox folder shown under **System health**.

## Optional AI

Nothing needs AI. Two optional paths exist: copy a prepared request into any AI chat and paste the answer back, or run a [llama.cpp](https://github.com/ggml-org/llama.cpp) server on the same computer and set `REVENUE_OS_LLAMA_URL`. Addresses outside this computer are refused.

## Test status

All connectors are tested against mocked answers only. No live account has been connected yet. Start with one low-risk account.

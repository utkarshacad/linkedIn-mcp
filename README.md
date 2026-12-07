# LinkedIn MCP (local, read-only)

A local MCP server that gives Claude live, read-only access to **your own** LinkedIn account.
It drives a real Chromium browser with a profile you sign in to once, loads LinkedIn pages
the way you would, and returns what's on them. No third-party server, no API key, and your
password is never stored or handled by this code: you type it into LinkedIn's own login page.

## How it works

- `python run_server.py login` opens a visible browser at linkedin.com/login. You sign in (including 2FA).
  Cookies are saved to `%USERPROFILE%\.linkedin-mcp\browser-profile`.
- When Claude calls a tool, the server reuses that profile in a hidden browser, opens the relevant
  LinkedIn page, scrolls if needed, and returns the page text (plus links such as profile or thread URLs).
- Since it reads pages rather than calling hard-coded internal APIs, it keeps working when LinkedIn
  renames its endpoints. For exact fields, `capture_page_api` returns the JSON LinkedIn's own web
  app loaded for a page.
- Premium features (full profile-viewer list, job applicant insights, company insights) show up
  automatically if your account has them, because the tools see what you see.

## Tools

| Tool | What it returns |
|---|---|
| `get_profile(profile="me", section=...)` | Your profile or anyone's: overview, experience, education, skills, certifications, projects, recommendations… |
| `get_my_activity(kind)` | Your posts, comments, reactions, with counts |
| `get_profile_viewers()` | Who viewed your profile |
| `get_analytics(kind)` | Dashboard, post impressions, audience, search appearances |
| `get_connections(limit)` | Connections, newest first |
| `get_invitations(direction)` | Pending invites received or sent |
| `get_followers(kind)` | Followers / following |
| `get_conversations(limit, filter)` | Inbox, with thread URLs |
| `get_conversation(thread)` | A full message thread |
| `get_feed(limit)` / `get_notifications(limit)` / `get_post(url)` | Feed, notifications, a single post with comments |
| `search_jobs(...)` / `get_job(id)` / `get_my_jobs(kind)` | Job search, job details, saved/applied jobs |
| `get_saved_posts()` | Saved posts |
| `search_people(...)` / `search(...)` / `get_company(...)` | People, posts, companies, groups, events |
| `read_linkedin_page(url)` | Any other linkedin.com page |
| `capture_page_api(url)` | Raw Voyager JSON the page loaded |
| `voyager_get(path)` | Raw read-only GET to LinkedIn's internal API |

Nothing in the server posts, likes, messages, connects or changes settings.

## ⚠️ Account risk: read this

Automated access breaks LinkedIn's User Agreement (section 8.2), even when it's only your own data.
LinkedIn detects it and can restrict or permanently ban accounts. This server keeps the risk low
but can't remove it:

- It waits **4–9 seconds between page loads**, with randomized timing (`LINKEDIN_MCP_MIN_DELAY` / `MAX_DELAY`).
- It stops after **300 page loads per 24 hours** (`LINKEDIN_MCP_DAILY_CAP`).
- It is read-only and uses your normal session from your normal IP.

Don't raise those limits much, and avoid bulk jobs like "fetch all 2,000 connections' full profiles".
If LinkedIn ever asks you to verify (a checkpoint), stop using the tool for a few days.

## Setup (Windows)

```powershell
cd "$env:USERPROFILE\Desktop\LinkedIn MCP"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe run_server.py login
```

> If `pip` fails with `InvalidChunkLength` / `Connection broken`, your antivirus's HTTPS scanning
> (AVG/Avast "Web Shield") is mangling downloads. Pause it, or add exceptions for `pypi.org`,
> `files.pythonhosted.org` and `playwright.download.prss.microsoft.com` / `cdn.playwright.dev`,
> then run the commands again.

### Register with Claude Code

```powershell
claude mcp add linkedin --scope user -- "$env:USERPROFILE\Desktop\LinkedIn MCP\.venv\Scripts\python.exe" "$env:USERPROFILE\Desktop\LinkedIn MCP\run_server.py"
```

### Register with Claude Desktop (Chat tab)

Add to `%APPDATA%\Claude\claude_desktop_config.json` (replace `<you>` with your Windows user name), then restart Claude:

```json
{
  "mcpServers": {
    "linkedin": {
      "command": "C:\\Users\\<you>\\Desktop\\LinkedIn MCP\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Users\\<you>\\Desktop\\LinkedIn MCP\\run_server.py"]
    }
  }
}
```

## Settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `LINKEDIN_MCP_HEADLESS` | `true` | `false` shows the browser while it works (handy for debugging) |
| `LINKEDIN_MCP_MIN_DELAY` / `MAX_DELAY` | `4` / `9` | Seconds between page loads |
| `LINKEDIN_MCP_DAILY_CAP` | `300` | Max page loads per rolling 24h |
| `LINKEDIN_MCP_PROFILE_DIR` | `~/.linkedin-mcp/browser-profile` | Where the signed-in browser profile lives (treat it like a password) |

## When things break

- **"session expired" / redirected to login or checkpoint:** run `run_server.py login` again.
- **A tool returns little text:** LinkedIn changed that page's layout or URL. Use `read_linkedin_page`
  with the URL you see in your own browser, or set `LINKEDIN_MCP_HEADLESS=false` to watch what happens.

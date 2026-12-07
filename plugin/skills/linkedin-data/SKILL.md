---
name: linkedin-data
description: Use whenever the user asks about their own LinkedIn: profile, posts, comments, reactions, who viewed their profile, analytics/impressions, connections, invitations, followers, LinkedIn messages/inbox, notifications, feed, saved or applied jobs, job search, or looking up a person or company on LinkedIn, e.g. "how did my last post do", "any new LinkedIn messages", "who viewed my profile".
---

Answer from the user's live LinkedIn account through the `linkedin` tools (read-only; nothing posts, messages or connects).

- Each call loads real LinkedIn pages with a deliberate 4-9 second delay to protect the account, and there is a daily cap. Prefer one well-chosen call over many and reuse results already in the conversation. Never loop over many profiles in bulk.
- Profile: `get_profile` (profile "me" by default; `section` for full experience, skills, etc.). Activity and stats: `get_my_activity`, `get_profile_viewers`, `get_analytics`.
- Network: `get_connections`, `get_invitations`, `get_followers`. Messages: `get_conversations`, then `get_conversation` with a thread URL from it.
- Feed and alerts: `get_feed`, `get_notifications`, `get_post`. Jobs: `search_jobs`, `get_job`, `get_my_jobs`. Lookup: `search_people`, `search`, `get_company`.
- Anything else on linkedin.com: `read_linkedin_page` with the URL. For exact ids or dates: `capture_page_api`.
- If a tool says there is no session or it expired, tell the user to run this once and sign in in the window that opens:
  `& "$env:USERPROFILE\Desktop\LinkedIn MCP\.venv\Scripts\python.exe" "$env:USERPROFILE\Desktop\LinkedIn MCP\run_server.py" login`
- If LinkedIn shows a verification checkpoint, tell the user to stop using the tools for a few days.

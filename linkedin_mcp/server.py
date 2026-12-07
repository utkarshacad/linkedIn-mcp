"""LinkedIn MCP server: live, read-only access to your own LinkedIn account.

Every tool loads the real LinkedIn page in your signed-in browser profile and
returns its text, so it keeps working when LinkedIn changes its internal APIs.
"""

from __future__ import annotations

import json
from typing import Literal
from urllib.parse import quote_plus

from mcp.server.fastmcp import FastMCP

from .browser import SESSION, NotLoggedIn

mcp = FastMCP(
    "linkedin",
    instructions=(
        "Live read-only access to the user's own LinkedIn account through their signed-in browser session. "
        "Each call loads real LinkedIn pages with a deliberate delay of several seconds, so prefer one well-chosen "
        "call over many, and reuse results already in the conversation. If a dedicated tool does not exist for "
        "something, use read_linkedin_page with the LinkedIn URL. If a tool says the session expired, tell the user "
        "to run `python run_server.py login`."
    ),
)


async def _read(url: str, scrolls: int = 0, max_chars: int = 30000, links: str | None = None) -> str:
    try:
        return await SESSION.read(url, scrolls=scrolls, max_chars=max_chars, link_pattern=links)
    except NotLoggedIn as e:
        return f"ERROR: {e}"


def _scrolls(limit: int, per_scroll: int = 10, cap: int = 25) -> int:
    return max(0, min(cap, (limit + per_scroll - 1) // per_scroll - 1))


# ---------------------------------------------------------------- profile
ProfileSection = Literal[
    "overview", "experience", "education", "skills", "certifications", "projects",
    "languages", "recommendations", "honors", "courses", "volunteering", "publications",
]


@mcp.tool()
async def get_profile(profile: str = "me", section: ProfileSection = "overview") -> str:
    """Get a LinkedIn profile, yours by default.

    profile: "me", a public id like "satyanadella", or a full profile URL.
    section: "overview" for the main page (headline, about, top sections), or a detail
    section such as "experience" or "skills" for the complete list.
    """
    if profile.startswith("http"):
        base = profile.split("?")[0].rstrip("/")
    else:
        base = f"/in/{profile.strip('/')}"
    url = base + "/" if section == "overview" else f"{base}/details/{section}/"
    return await _read(url, scrolls=2)


@mcp.tool()
async def get_my_activity(kind: Literal["all", "posts", "comments", "reactions", "images", "videos"] = "posts",
                          limit: int = 20, profile: str = "me") -> str:
    """Your own (or someone's) recent posts, comments or reactions, with engagement counts shown on the page."""
    path = {"all": "all", "posts": "shares", "comments": "comments", "reactions": "reactions",
            "images": "images", "videos": "videos"}[kind]
    return await _read(f"/in/{profile}/recent-activity/{path}/", scrolls=_scrolls(limit, 5), max_chars=50000)


@mcp.tool()
async def get_profile_viewers() -> str:
    """Who viewed your profile (Premium shows the full 90-day list; free accounts see a few)."""
    return await _read("/me/profile-views/", scrolls=4, max_chars=40000)


@mcp.tool()
async def get_analytics(kind: Literal["dashboard", "content", "audience", "search_appearances", "profile_views"] = "dashboard") -> str:
    """Your analytics: post impressions, follower and audience stats, search appearances."""
    url = {
        "dashboard": "/dashboard/",
        "content": "/analytics/creator/content/",
        "audience": "/analytics/creator/audience/",
        "search_appearances": "/analytics/search-appearances/",
        "profile_views": "/analytics/profile-views/",
    }[kind]
    return await _read(url, scrolls=1)


# ---------------------------------------------------------------- network
@mcp.tool()
async def get_connections(limit: int = 40) -> str:
    """Your 1st-degree connections, most recently added first, with headline and profile URL.

    Each ~10 extra connections costs a scroll (a couple of seconds); capped at about 250 per call.
    """
    return await _read("/mynetwork/invite-connect/connections/", scrolls=_scrolls(limit),
                       max_chars=80000, links=r"linkedin\.com/in/")


@mcp.tool()
async def get_invitations(direction: Literal["received", "sent"] = "received") -> str:
    """Pending connection invitations you received or sent."""
    url = "/mynetwork/invitation-manager/" + ("sent/" if direction == "sent" else "")
    return await _read(url, scrolls=3, links=r"linkedin\.com/in/")


@mcp.tool()
async def get_followers(kind: Literal["followers", "following"] = "followers") -> str:
    """People who follow you, or people/pages you follow."""
    url = "/mynetwork/network-manager/people-follow/followers/" if kind == "followers" \
        else "/mynetwork/network-manager/people-follow/following/"
    return await _read(url, scrolls=4, links=r"linkedin\.com/(in|company)/")


# ---------------------------------------------------------------- messaging
@mcp.tool()
async def get_conversations(limit: int = 20, filter: Literal["all", "unread", "inmail", "archived"] = "all") -> str:
    """Your message inbox: latest conversations with snippet, sender and time, plus each thread's URL
    (pass that to get_conversation to read the whole thread)."""
    url = "/messaging/" if filter == "all" else f"/messaging/?filter={filter.upper()}"
    return await _read(url, scrolls=_scrolls(limit), max_chars=40000, links=r"/messaging/thread/")


@mcp.tool()
async def get_conversation(thread: str) -> str:
    """Read one message thread in full. thread: a thread URL or id from get_conversations."""
    url = thread if thread.startswith("http") else f"/messaging/thread/{thread.strip('/')}/"
    return await _read(url, scrolls=0, max_chars=60000)


# ---------------------------------------------------------------- feed & notifications
@mcp.tool()
async def get_feed(limit: int = 15) -> str:
    """Your home feed as you'd see it right now."""
    return await _read("/feed/", scrolls=_scrolls(limit, 4, 15), max_chars=60000)


@mcp.tool()
async def get_notifications(limit: int = 30) -> str:
    """Your notifications (reactions, comments, mentions, job alerts, etc.)."""
    return await _read("/notifications/", scrolls=_scrolls(limit), max_chars=40000)


@mcp.tool()
async def get_post(url: str) -> str:
    """A single post with its comments. url: the post's URL (…/posts/… or …/feed/update/urn:li:activity:…)."""
    return await _read(url, scrolls=2, max_chars=50000)


# ---------------------------------------------------------------- jobs
@mcp.tool()
async def search_jobs(keywords: str, location: str = "", remote: bool = False, easy_apply: bool = False,
                      posted_within_days: int = 0) -> str:
    """Search LinkedIn jobs. Returns the result list with each job's URL (use get_job for details)."""
    q = f"/jobs/search/?keywords={quote_plus(keywords)}"
    if location:
        q += f"&location={quote_plus(location)}"
    if remote:
        q += "&f_WT=2"
    if easy_apply:
        q += "&f_AL=true"
    if posted_within_days:
        q += f"&f_TPR=r{posted_within_days * 86400}"
    return await _read(q, scrolls=2, max_chars=40000, links=r"/jobs/view/")


@mcp.tool()
async def get_job(job: str) -> str:
    """Full job posting, including Premium insights (applicant counts, how you compare) when your account has them.
    job: a job id or URL."""
    url = job if job.startswith("http") else f"/jobs/view/{job}/"
    return await _read(url, scrolls=1, max_chars=40000)


@mcp.tool()
async def get_my_jobs(kind: Literal["saved", "applied", "in_progress", "archived"] = "saved") -> str:
    """Jobs you saved, applied to, are in progress on, or archived."""
    card = {"saved": "SAVED", "applied": "APPLIED", "in_progress": "IN_PROGRESS", "archived": "ARCHIVED"}[kind]
    return await _read(f"/my-items/saved-jobs/?cardType={card}", scrolls=3, links=r"/jobs/view/")


@mcp.tool()
async def get_saved_posts() -> str:
    """Posts and articles you saved."""
    return await _read("/my-items/saved-posts/", scrolls=3, max_chars=50000)


# ---------------------------------------------------------------- search & companies
@mcp.tool()
async def search_people(keywords: str, network: Literal["any", "1st", "2nd", "3rd"] = "any", page: int = 1) -> str:
    """Search people. network filters by connection degree."""
    q = f"/search/results/people/?keywords={quote_plus(keywords)}&page={page}"
    if network != "any":
        q += '&network=%5B%22' + {"1st": "F", "2nd": "S", "3rd": "O"}[network] + '%22%5D'
    return await _read(q, links=r"linkedin\.com/in/")


@mcp.tool()
async def search(keywords: str, vertical: Literal["all", "posts", "companies", "groups", "events", "schools"] = "all") -> str:
    """General LinkedIn search (posts, companies, groups, events, schools)."""
    path = "all" if vertical == "all" else {"posts": "content", "companies": "companies", "groups": "groups",
                                            "events": "events", "schools": "schools"}[vertical]
    return await _read(f"/search/results/{path}/?keywords={quote_plus(keywords)}", scrolls=1, max_chars=40000)


@mcp.tool()
async def get_company(company: str, tab: Literal["about", "posts", "jobs", "people", "insights"] = "about") -> str:
    """A company page. company: its slug (e.g. "microsoft") or URL. "insights" needs Premium."""
    base = company.split("?")[0].rstrip("/") if company.startswith("http") else f"/company/{company.strip('/')}"
    return await _read(f"{base}/{tab}/", scrolls=1, max_chars=40000)


# ---------------------------------------------------------------- escape hatches
@mcp.tool()
async def read_linkedin_page(url: str, scrolls: int = 0, max_chars: int = 30000, link_pattern: str = "") -> str:
    """Read any linkedin.com page in your session (e.g. a group, an event, your Premium page, settings pages).

    scrolls: how many times to scroll to load more (0-25). link_pattern: optional regex; matching links are listed.
    """
    return await _read(url, scrolls=max(0, min(25, scrolls)), max_chars=max_chars, links=link_pattern or None)


@mcp.tool()
async def capture_page_api(url: str, url_filter: str = "", max_chars: int = 40000) -> str:
    """Load a LinkedIn page and return the structured JSON LinkedIn's own web app fetched for it
    (Voyager API responses). Use when you need exact fields (ids, dates, counts) that page text lacks."""
    try:
        _, captured = await SESSION.goto(url, capture_api=True)
    except NotLoggedIn as e:
        return f"ERROR: {e}"
    if url_filter:
        captured = [c for c in captured if url_filter in c["url"]]
    out, used = [], 0
    for c in captured:
        chunk = f"### {c['status']} {c['url']}\n{c['body']}"
        if used + len(chunk) > max_chars:
            out.append(f"### {c['status']} {c['url']}\n[body omitted: {len(c['body'])} chars; narrow with url_filter]")
            continue
        out.append(chunk)
        used += len(chunk)
    return "\n\n".join(out) or "No Voyager API responses captured for that page."


@mcp.tool()
async def voyager_get(path: str, max_chars: int = 40000) -> str:
    """Raw read-only GET to LinkedIn's internal API with your session, e.g. "me" or
    "identity/wvmpCards". Endpoints change without notice; find current ones with capture_page_api."""
    try:
        res = await SESSION.voyager(path)
    except NotLoggedIn as e:
        return f"ERROR: {e}"
    body = res["body"]
    try:
        body = json.dumps(json.loads(body), separators=(",", ":"))
    except Exception:
        pass
    return f"HTTP {res['status']}\n{body[:max_chars]}"


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()

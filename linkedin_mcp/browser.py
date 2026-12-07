"""Persistent, rate-limited browser session for LinkedIn.

You sign in once yourself (``python run_server.py login``); the session cookies
live in a local browser profile folder and are reused for every tool call.
Your password never passes through this code.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from playwright.async_api import BrowserContext, Page, Response, async_playwright

BASE = "https://www.linkedin.com"
PROFILE_DIR = Path(os.environ.get("LINKEDIN_MCP_PROFILE_DIR", Path.home() / ".linkedin-mcp" / "browser-profile"))
HEADLESS = os.environ.get("LINKEDIN_MCP_HEADLESS", "true").lower() not in ("0", "false", "no")
# Seconds between page loads. Keep this generous: bursts of requests are what get accounts flagged.
MIN_DELAY = float(os.environ.get("LINKEDIN_MCP_MIN_DELAY", "4"))
MAX_DELAY = float(os.environ.get("LINKEDIN_MCP_MAX_DELAY", "9"))
# Hard cap on page loads per rolling 24h, as a safety net.
DAILY_CAP = int(os.environ.get("LINKEDIN_MCP_DAILY_CAP", "300"))
USAGE_FILE = PROFILE_DIR.parent / "usage.json"

# Collapses LinkedIn's very whitespace-heavy innerText.
_WS = re.compile(r"[ \t ]+")
_NL = re.compile(r"\n\s*\n+")

SCROLL_JS = """
async (rounds) => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < rounds; i++) {
    window.scrollTo(0, document.body.scrollHeight);
    // Scroll inner panes too (messaging list, modals, etc.).
    for (const el of document.querySelectorAll('*')) {
      if (el.scrollHeight > el.clientHeight + 50) {
        const s = getComputedStyle(el).overflowY;
        if (s === 'auto' || s === 'scroll') el.scrollTop = el.scrollHeight;
      }
    }
    // Click "Show more results" style buttons if present.
    for (const b of document.querySelectorAll('button')) {
      const t = (b.innerText || '').trim().toLowerCase();
      if (t === 'show more results' || t === 'load more' || t === 'see more results') { b.click(); break; }
    }
    await sleep(1200 + Math.random() * 900);
  }
}
"""

TEXT_JS = """
() => {
  const root = document.querySelector('main') || document.querySelector('[role=main]') || document.body;
  return root.innerText;
}
"""

LINKS_JS = """
(pattern) => {
  const re = new RegExp(pattern);
  const out = [], seen = new Set();
  for (const a of document.querySelectorAll('a[href]')) {
    const href = a.href.split('?')[0];
    if (!re.test(href) || seen.has(href)) continue;
    seen.add(href);
    out.push({ url: href, text: (a.innerText || a.getAttribute('aria-label') || '').trim().replace(/\\s+/g, ' ').slice(0, 160) });
  }
  return out;
}
"""

# Runs inside the logged-in page so it carries LinkedIn's own cookies + CSRF token.
VOYAGER_JS = """
async (path) => {
  const m = document.cookie.match(/JSESSIONID="?([^";]+)"?/);
  const r = await fetch(path, {
    credentials: 'include',
    headers: {
      'csrf-token': m ? m[1] : '',
      'accept': 'application/vnd.linkedin.normalized+json+2.1',
      'x-restli-protocol-version': '2.0.0',
      'x-li-lang': 'en_US',
    },
  });
  return { status: r.status, body: await r.text() };
}
"""


class NotLoggedIn(RuntimeError):
    pass


@dataclass
class Session:
    _pw: object | None = None
    _ctx: BrowserContext | None = None
    _page: Page | None = None
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    _last_nav: float = 0.0

    async def _ensure(self) -> Page:
        if self._page and not self._page.is_closed():
            return self._page
        if not PROFILE_DIR.exists():
            raise NotLoggedIn(
                "No LinkedIn session yet. Run `python run_server.py login` once and sign in in the window that opens."
            )
        self._pw = await async_playwright().start()
        self._ctx = await self._pw.chromium.launch_persistent_context(
            str(PROFILE_DIR),
            headless=HEADLESS,
            viewport={"width": 1366, "height": 900},
            locale="en-US",
            args=["--disable-blink-features=AutomationControlled"],
        )
        self._page = self._ctx.pages[0] if self._ctx.pages else await self._ctx.new_page()
        return self._page

    async def close(self) -> None:
        if self._ctx:
            await self._ctx.close()
        if self._pw:
            await self._pw.stop()
        self._ctx = self._page = self._pw = None

    # ---- rate limiting -------------------------------------------------
    def _count_usage(self) -> None:
        now = time.time()
        try:
            stamps = json.loads(USAGE_FILE.read_text())
        except Exception:
            stamps = []
        stamps = [t for t in stamps if now - t < 86400]
        if len(stamps) >= DAILY_CAP:
            raise RuntimeError(
                f"Daily safety cap of {DAILY_CAP} LinkedIn page loads reached. "
                "Raise LINKEDIN_MCP_DAILY_CAP if you really want more, but this protects your account."
            )
        stamps.append(now)
        USAGE_FILE.parent.mkdir(parents=True, exist_ok=True)
        USAGE_FILE.write_text(json.dumps(stamps))

    async def _throttle(self) -> None:
        wait = self._last_nav + random.uniform(MIN_DELAY, MAX_DELAY) - time.time()
        if wait > 0:
            await asyncio.sleep(wait)
        self._count_usage()
        self._last_nav = time.time()

    # ---- primitives ----------------------------------------------------
    async def goto(self, url: str, scrolls: int = 0, capture_api: bool = False) -> tuple[Page, list[dict]]:
        if not url.startswith("http"):
            url = BASE + (url if url.startswith("/") else "/" + url)
        host = urlparse(url).hostname or ""
        if host != "linkedin.com" and not host.endswith(".linkedin.com"):
            raise ValueError("Only linkedin.com URLs are allowed.")

        captured: list[dict] = []

        async def on_response(resp: Response) -> None:
            if "/voyager/api/" not in resp.url:
                return
            try:
                if "json" in (resp.headers.get("content-type") or ""):
                    captured.append({"url": resp.url, "status": resp.status, "body": await resp.text()})
            except Exception:
                pass

        async with self._lock:
            page = await self._ensure()
            await self._throttle()
            if capture_api:
                page.on("response", on_response)
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                if any(s in page.url for s in ("/login", "/checkpoint", "/authwall", "/uas/")):
                    raise NotLoggedIn(
                        f"LinkedIn redirected to {page.url}. Your session expired or needs verification: "
                        "run `python run_server.py login` again."
                    )
                try:
                    await page.wait_for_load_state("networkidle", timeout=12000)
                except Exception:
                    pass  # LinkedIn keeps long-polling; fine.
                await page.wait_for_timeout(1500 + random.randint(0, 1500))
                if scrolls:
                    await page.evaluate(SCROLL_JS, scrolls)
            finally:
                if capture_api:
                    page.remove_listener("response", on_response)
            return page, captured

    async def read(self, url: str, scrolls: int = 0, max_chars: int = 30000, link_pattern: str | None = None) -> str:
        page, _ = await self.goto(url, scrolls)
        text = clean(await page.evaluate(TEXT_JS))
        out = f"URL: {page.url}\n\n{text[:max_chars]}"
        if len(text) > max_chars:
            out += f"\n\n[truncated: {len(text) - max_chars} more characters; raise max_chars to see them]"
        if link_pattern:
            links = await page.evaluate(LINKS_JS, link_pattern)
            out += "\n\nLINKS:\n" + "\n".join(f"- {l['text']} -> {l['url']}" for l in links)
        return out

    async def voyager(self, path: str) -> dict:
        if not path.startswith("/voyager/api/"):
            path = "/voyager/api/" + path.lstrip("/")
        async with self._lock:
            page = await self._ensure()
            if "linkedin.com" not in page.url:
                await self._throttle()
                await page.goto(BASE + "/feed/", wait_until="domcontentloaded", timeout=45000)
            await self._throttle()
            return await page.evaluate(VOYAGER_JS, path)


def clean(text: str) -> str:
    lines = [_WS.sub(" ", l).strip() for l in text.splitlines()]
    # LinkedIn often renders each label twice (visible + screen-reader copy); drop exact back-to-back dupes.
    deduped: list[str] = []
    for l in lines:
        if l and deduped and deduped[-1] == l:
            continue
        deduped.append(l)
    return _NL.sub("\n\n", "\n".join(deduped)).strip()


async def interactive_login() -> None:
    """Opens a visible browser so you can sign in yourself (incl. 2FA)."""
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        ctx = await pw.chromium.launch_persistent_context(
            str(PROFILE_DIR),
            headless=False,
            viewport={"width": 1280, "height": 860},
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await page.goto(BASE + "/login")
        print("Sign in to LinkedIn in the browser window (complete any 2FA). Waiting up to 5 minutes...")
        try:
            await page.wait_for_url(re.compile(r".*linkedin\.com/(feed|in/|mynetwork).*"), timeout=300_000)
            await page.wait_for_timeout(3000)
            print("Signed in. Session saved to", PROFILE_DIR)
        except Exception:
            print("Timed out waiting for sign-in. Run the login command again.")
        await ctx.close()


SESSION = Session()

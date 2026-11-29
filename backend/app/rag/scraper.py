"""Playwright crawler: same-domain BFS from PORTAL_BASE_URL, respecting robots.txt.

Uses the sync Playwright API; call `crawl_portal` from a worker thread
(e.g. `asyncio.to_thread`) so the FastAPI event loop is never blocked.
"""
from __future__ import annotations

import urllib.robotparser
from collections import deque
from dataclasses import dataclass
from urllib.parse import urldefrag, urljoin, urlparse

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from app.config import get_settings

USER_AGENT = "support-crew-live/1.0 (+knowledge-base crawler)"
NAV_TIMEOUT_MS = 15_000


@dataclass
class Page:
    url: str
    title: str
    text: str


def clean_html(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg", "form"]):
        tag.decompose()
    title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    main = soup.find("main") or soup.find("article") or soup.body or soup
    text = " ".join(main.get_text(separator=" ").split())
    return title, text


def _robots(base: str) -> urllib.robotparser.RobotFileParser:
    rp = urllib.robotparser.RobotFileParser()
    parsed = urlparse(base)
    rp.set_url(f"{parsed.scheme}://{parsed.netloc}/robots.txt")
    try:
        rp.read()
    except Exception:
        # unreachable robots.txt -> parser defaults to allow-all
        pass
    return rp


def crawl_portal(base_url: str | None = None, max_pages: int | None = None, max_depth: int | None = None) -> list[Page]:
    s = get_settings()
    base_url = base_url or s.portal_base_url
    max_pages = max_pages or s.max_pages
    max_depth = s.max_depth if max_depth is None else max_depth
    domain = urlparse(base_url).netloc
    rp = _robots(base_url)

    pages: list[Page] = []
    seen: set[str] = {base_url}
    queue: deque[tuple[str, int]] = deque([(base_url, 0)])

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(user_agent=USER_AGENT)
        page = ctx.new_page()
        try:
            while queue and len(pages) < max_pages:
                url, depth = queue.popleft()
                if not rp.can_fetch(USER_AGENT, url):
                    continue
                try:
                    page.goto(url, timeout=NAV_TIMEOUT_MS, wait_until="domcontentloaded")
                    html = page.content()
                except Exception:
                    continue
                title, text = clean_html(html)
                if len(text) > 100:
                    pages.append(Page(url=url, title=title or url, text=text))
                if depth >= max_depth:
                    continue
                hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.getAttribute('href'))")
                for href in hrefs:
                    if not href:
                        continue
                    nxt, _ = urldefrag(urljoin(url, href))
                    pu = urlparse(nxt)
                    if pu.scheme not in ("http", "https") or pu.netloc != domain or nxt in seen:
                        continue
                    seen.add(nxt)
                    queue.append((nxt, depth + 1))
        finally:
            browser.close()
    return pages

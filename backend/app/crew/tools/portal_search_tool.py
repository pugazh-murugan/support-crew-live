"""Live portal search with Playwright (sync API, run inside the crew worker thread)."""
from __future__ import annotations

import json
from typing import Callable, Optional
from urllib.parse import quote_plus, urljoin, urlparse

import httpx
from crewai.tools import BaseTool
from playwright.sync_api import sync_playwright
from pydantic import BaseModel, Field

from app.config import get_settings
from app.rag.scraper import USER_AGENT, clean_html

NAV_TIMEOUT_MS = 15_000
TOP_N = 5
OPEN_TOP = 2
MAX_TEXT = 4000


class PortalInput(BaseModel):
    query: str = Field(..., description="Search query for the live support portal")


def _extract_results(page, base_url: str) -> list[dict]:
    """Generic result extraction: links with visible text, preferring result-like containers."""
    js = """
    () => {
      const sel = ['[class*=result] a[href]', 'article a[href]', 'main a[href]', 'a[href]'];
      for (const s of sel) {
        const els = Array.from(document.querySelectorAll(s))
          .filter(a => (a.innerText || '').trim().length > 8);
        if (els.length >= 2) {
          return els.slice(0, 40).map(a => {
            const box = a.closest('li, article, div') || a.parentElement;
            return { title: a.innerText.trim().slice(0, 140),
                     href: a.getAttribute('href'),
                     snippet: ((box && box.innerText) || '').trim().slice(0, 240) };
          });
        }
      }
      return [];
    }
    """
    seen, out = set(), []
    for r in page.evaluate(js):
        href = urljoin(base_url, r["href"] or "")
        if not href.startswith("http") or href in seen or "#" in href.split("/")[-1][:1]:
            continue
        seen.add(href)
        out.append({"title": r["title"], "url": href, "snippet": r["snippet"]})
        if len(out) >= TOP_N:
            break
    return out


def run_portal_search(query: str) -> dict:
    s = get_settings()
    url = s.portal_search_url.format(query=quote_plus(query))
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                ctx = browser.new_context(user_agent=USER_AGENT)
                page = ctx.new_page()
                page.goto(url, timeout=NAV_TIMEOUT_MS, wait_until="domcontentloaded")
                results = _extract_results(page, url)
                pages = []
                for r in results[:OPEN_TOP]:
                    try:
                        page.goto(r["url"], timeout=NAV_TIMEOUT_MS, wait_until="domcontentloaded")
                        _, text = clean_html(page.content())
                        pages.append({"url": r["url"], "title": r["title"], "text": text[:MAX_TEXT]})
                    except Exception as e:
                        pages.append({"url": r["url"], "title": r["title"], "text": "", "error": str(e)[:200]})
            finally:
                browser.close()
        return {"ok": True, "search_url": url, "results": results, "pages": pages}
    except Exception as e:
        return {"ok": False, "search_url": url, "error": f"Portal search failed: {str(e)[:300]}", "results": [], "pages": []}


SERPAPI_URL = "https://serpapi.com/search.json"


def _redact(msg: str, secret: str) -> str:
    return msg.replace(secret, "***") if secret else msg


def run_serpapi_search(query: str) -> dict:
    """Web search through SerpAPI, then read the top pages. Same result shape as run_portal_search.

    Never raises and never leaks the API key into messages (they are streamed to the UI).
    """
    s = get_settings()
    key = s.serpapi_api_key
    q = query
    if s.serpapi_site_restrict:
        host = urlparse(s.portal_base_url).netloc
        if host:
            q = f"site:{host} {query}"
    params = {"engine": s.serpapi_engine, "q": q, "num": s.serpapi_num_results, "api_key": key}
    search_url = f"{SERPAPI_URL}?engine={s.serpapi_engine}&q={quote_plus(q)}"
    try:
        with httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
            resp = client.get(SERPAPI_URL, params=params)
            try:
                body = resp.json()
            except ValueError:
                body = {}
            if resp.status_code != 200 or body.get("error"):
                err = body.get("error") or f"HTTP {resp.status_code}"
                return {"ok": False, "search_url": search_url, "error": _redact(f"SerpAPI error: {err}", key)[:300], "results": [], "pages": []}

            results = []
            for r in (body.get("organic_results") or [])[: s.serpapi_num_results]:
                link = r.get("link") or ""
                if link.startswith("http"):
                    results.append({"title": r.get("title") or link, "url": link, "snippet": r.get("snippet") or ""})

            pages = []
            for r in results[:OPEN_TOP]:
                text = ""
                try:
                    page_resp = client.get(r["url"])
                    page_resp.raise_for_status()
                    if "html" in page_resp.headers.get("content-type", "html"):
                        _, text = clean_html(page_resp.text)
                except Exception:
                    pass  # blocked / non-HTML: fall back to the search snippet below
                text = (text or r["snippet"])[:MAX_TEXT]
                pages.append({"url": r["url"], "title": r["title"], "text": text})
        return {"ok": True, "search_url": search_url, "results": results, "pages": pages}
    except Exception as e:
        return {"ok": False, "search_url": search_url, "error": _redact(f"Web search failed: {e}", key)[:300], "results": [], "pages": []}


def run_search(query: str) -> dict:
    """SerpAPI when a key is configured, otherwise the Playwright portal search."""
    if get_settings().serpapi_api_key:
        return run_serpapi_search(query)
    return run_portal_search(query)


class PortalSearchTool(BaseTool):
    name: str = "portal_live_search"
    description: str = (
        "Search the live web / support portal (SerpAPI when configured, otherwise a real browser). "
        "Returns top results (title, url, snippet) and the main text of the top 2 pages."
    )
    args_schema: type[BaseModel] = PortalInput
    on_event: Optional[Callable] = None

    def _run(self, query: str) -> str:
        if self.on_event:
            self.on_event("tool_called", "search", "Searching the web…" if get_settings().serpapi_api_key else "Opening portal…", {"query": query})
        result = run_search(query)
        if self.on_event:
            msg = (
                f"Read {sum(1 for pg in result['pages'] if pg.get('text'))} portal page(s)"
                if result["ok"]
                else result["error"]
            )
            read = [pg["url"] for pg in result["pages"] if pg.get("text")]
            self.on_event(
                "tool_result", "search", msg,
                {"results": len(result["results"]), "pages_read": read, "error": result.get("error")},
            )
        return json.dumps(result)

import httpx
from bs4 import BeautifulSoup
from urllib.parse import urlencode
import time
import sys
import asyncio

try:
    from playwright.sync_api import sync_playwright
except Exception:
    sync_playwright = None

BASE = "https://archiveofourown.org"


def _search_page(query: str, page: int = 1):
    """Fetch a search results page from AO3 using the simple query parameter.

    The site may block non-browser clients (403). To reduce chances of blocking we:
    - use realistic browser headers
    - perform an initial GET to the homepage to acquire cookies
    - follow redirects
    If AO3 still returns 403, the caller will receive the httpx.HTTPStatusError and can
    decide to fall back to a browser-based scraper.
    """
    params = {
        "commit": "Search",
        "work_search[query]": query,
        "page": str(page),
    }
    url = f"{BASE}/works/search?{urlencode(params)}"

    # Use a realistic browser-like header set
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9,pt-BR;q=0.8,pt;q=0.7",
        "Referer": BASE + "/",
        "Upgrade-Insecure-Requests": "1",
    }

    # Use a session so cookies are preserved between requests
    with httpx.Client(timeout=15.0, headers=headers, follow_redirects=True) as client:
        # warm up session: hit homepage to get cookies/anti-bot tokens
        try:
            client.get(BASE)
        except Exception:
            # ignore failures on warm-up; we'll attempt the main request anyway
            pass

        r = client.get(url)
        # If the site blocks us, httpx will raise on r.raise_for_status()
        try:
            r.raise_for_status()
            return r.text
        except httpx.HTTPStatusError as e:
            # If we get a 403 and Playwright is available, try a browser-rendered fallback
            status = e.response.status_code if e.response is not None else None
            if status == 403 and sync_playwright is not None:
                try:
                    return _search_page_playwright(url, headers=headers)
                except Exception:
                    # If Playwright fallback fails, re-raise original error
                    raise
            # re-raise for other statuses or if playwright not available
            raise


def _search_page_playwright(url: str, headers: dict = None) -> str:
    """Fallback using Playwright to render the page and return the final HTML.

    This requires `playwright` to be installed and the browsers to be installed with
    `playwright install`.
    """
    if sync_playwright is None:
        raise RuntimeError("playwright is not installed; install with 'pip install playwright' and run 'playwright install'")

    # On Windows, ensure Proactor event loop policy is set so subprocesses work
    try:
        if sys.platform.startswith("win"):
            try:
                asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
            except Exception:
                # ignore if policy can't be set
                pass
    except Exception:
        pass

    # Launch browser and navigate to the URL using Playwright sync API
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(user_agent=(headers.get("User-Agent") if headers else None))
            page = context.new_page()
            # we mimic a short wait for network activity; increase timeout if necessary
            page.goto(url, wait_until="networkidle", timeout=30000)
            # optionally wait a bit for JS-rendered content
            try:
                page.wait_for_timeout(1000)
            except Exception:
                pass
            content = page.content()
            try:
                context.close()
                browser.close()
            except Exception:
                pass
            return content
    except Exception as e:
        # propagate a clearer error
        raise RuntimeError(f"Playwright fallback failed: {e}")


def _parse_results(html: str):
    soup = BeautifulSoup(html, "lxml")
    results = []
    # AO3 renders works inside <ol class="work"> or <ol class="work index group"> — find list items
    for li in soup.find_all("li", class_="work"):
        # title & link
        title_tag = li.find("h4")
        title = None
        url = None
        if title_tag:
            a = title_tag.find("a")
            if a:
                title = a.get_text(strip=True)
                href = a.get("href")
                if href:
                    url = href if href.startswith("http") else BASE + href

        # author
        author = None
        auth_tag = li.find("a", rel="author")
        if auth_tag:
            author = auth_tag.get_text(strip=True)

        # summary
        summary_tag = li.find("blockquote", class_="summary")
        summary = summary_tag.get_text(" ", strip=True) if summary_tag else ""

        # tags
        tags = []
        tags_list = li.find("ul", class_="tags")
        if tags_list:
            for t in tags_list.find_all("a"):
                tags.append(t.get_text(strip=True))

        results.append({"title": title or "(sem título)", "url": url or "", "author": author, "summary": summary, "tags": tags})

    return results


def search_works(criteria: dict, max_results: int = 10):
    """Search AO3 by building a textual query from the criteria, scrape results and filter by tags/summary.

    Note: This is a best-effort scraper and may break if AO3 changes markup. Observe robots.txt and rate limits.
    """

    # Build a naive query: join ship + tags + extra
    parts = []
    if criteria.get("ship"):
        parts.append(criteria["ship"])
    parts.extend(criteria.get("tags") or [])
    parts.extend(criteria.get("extra") or [])
    query = " ".join(parts).strip()
    if not query:
        query = ""

    collected = []
    page = 1
    # fetch pages until we have enough
    while len(collected) < max_results and page <= 3:
        html = _search_page(query, page=page)
        items = _parse_results(html)
        if not items:
            break
        for it in items:
            # Basic filtering: check if all tags keywords appear in summary or tags
            match = True
            want_tags = [t.lower() for t in (criteria.get("tags") or [])]
            stext = (it.get("summary") or "").lower()
            atags = [t.lower() for t in (it.get("tags") or [])]
            for wt in want_tags:
                if wt not in stext and wt not in atags and wt not in (it.get("title") or "").lower():
                    match = False
                    break
            if match:
                collected.append(it)
                if len(collected) >= max_results:
                    break

        page += 1
        time.sleep(1.0)

    return collected[:max_results]

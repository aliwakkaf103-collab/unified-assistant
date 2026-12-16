"""Web search providers behind one interface (M5).

Default is off. Select A30_SEARCH_PROVIDER (off, brave, tavily, ddg). Brave/Tavily need
A30_SEARCH_API_KEY; ddg is a keyless Instant Answers source, not a full index. SearXNG can be added later as another provider without touching callers.
Results are untrusted data: titles and snippets come from the open web.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Protocol


class SearchUnavailable(RuntimeError):
    """No provider is configured, or the provider call failed."""


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str
    published: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"title": self.title, "url": self.url, "snippet": self.snippet, "published": self.published, "untrusted_content": True}


class SearchProvider(Protocol):
    name: str

    def search(self, query: str, limit: int) -> list[SearchResult]: ...


HttpFn = Callable[[str, dict[str, str], bytes | None, float], dict[str, Any]]


def _http_json(url: str, headers: dict[str, str], body: bytes | None, timeout: float) -> dict[str, Any]:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - fixed provider hosts only, never user URLs
        return json.loads(resp.read(2_000_000).decode("utf-8", "replace"))


def _clip(value: Any, n: int) -> str:
    return str(value or "").strip()[:n]


class BraveProvider:
    name = "brave"

    def __init__(self, api_key: str, http: HttpFn = _http_json, timeout: float = 10.0) -> None:
        self._key, self._http, self._timeout = api_key, http, timeout

    def search(self, query: str, limit: int) -> list[SearchResult]:
        url = "https://api.search.brave.com/res/v1/web/search?" + urllib.parse.urlencode({"q": query, "count": max(1, min(limit, 8))})
        data = self._http(url, {"Accept": "application/json", "X-Subscription-Token": self._key}, None, self._timeout)
        items = ((data.get("web") or {}).get("results")) or []
        return [
            SearchResult(_clip(i.get("title"), 200), _clip(i.get("url"), 2000), _clip(i.get("description"), 500), i.get("age") or i.get("page_age"))
            for i in items[:limit]
            if i.get("url")
        ]


class TavilyProvider:
    name = "tavily"

    def __init__(self, api_key: str, http: HttpFn = _http_json, timeout: float = 15.0) -> None:
        self._key, self._http, self._timeout = api_key, http, timeout

    def search(self, query: str, limit: int) -> list[SearchResult]:
        body = json.dumps({"query": query, "max_results": max(1, min(limit, 8)), "search_depth": "basic"}).encode()
        data = self._http(
            "https://api.tavily.com/search",
            {"Content-Type": "application/json", "Authorization": f"Bearer {self._key}"},
            body,
            self._timeout,
        )
        return [
            SearchResult(_clip(i.get("title"), 200), _clip(i.get("url"), 2000), _clip(i.get("content"), 500), i.get("published_date"))
            for i in (data.get("results") or [])[:limit]
            if i.get("url")
        ]



class DuckDuckGoInstantAnswers:
    """Keyless topic summaries, not a general web search index."""

    name = "ddg"

    def __init__(self, http: HttpFn | None = None) -> None:
        self._http = http

    def search(self, query: str, limit: int) -> list[SearchResult]:
        from policies import contains_secret

        if not query.strip() or len(query) > 300 or contains_secret(query):
            raise SearchUnavailable("Instant Answer query not accepted")
        params = {"q": query, "format": "json", "no_html": "1", "no_redirect": "1", "skip_disambig": "1"}
        url = "https://api.duckduckgo.com/"
        try:
            if self._http is not None:
                data = self._http(url + "?" + urllib.parse.urlencode(params), {"Accept": "application/json"}, None, 6)
            else:
                from app.public_provider_http import get

                data = get(url, params)
        except Exception:
            raise SearchUnavailable("DuckDuckGo Instant Answers unavailable") from None
        if not isinstance(data, dict):
            return []
        result: list[SearchResult] = []
        from app.verified_source_reply import safe_provider_label

        def append(title, link, text):
            if not isinstance(link, str) or not 1 <= len(link) <= 1800 or any(c.isspace() or not c.isprintable() for c in link):
                return
            try:
                parsed = urllib.parse.urlsplit(link)
                if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.port not in (443, None):
                    return
            except ValueError:
                return
            if not isinstance(title, str) or not isinstance(text, str):
                return
            title, text = safe_provider_label(title, 180), safe_provider_label(text, 500)
            if title and text and all(row.url != link for row in result):
                result.append(SearchResult(title, link, text))

        append(data.get("Heading"), data.get("AbstractURL"), data.get("Abstract"))
        related = data.get("RelatedTopics")
        if isinstance(related, list):
            for item in related[:12]:
                if isinstance(item, dict):
                    snippet = item.get("Text")
                    if isinstance(snippet, str):
                        append(snippet.split(" - ", 1)[0], item.get("FirstURL"), snippet)
        return result[:max(1, min(limit, 8))]

def provider_name() -> str:
    return (os.getenv("A30_SEARCH_PROVIDER") or "off").strip().lower()


def search_enabled() -> bool:
    name = provider_name()
    return name == "ddg" or (name in {"brave", "tavily"} and bool(os.getenv("A30_SEARCH_API_KEY")))


def daily_limit() -> int:
    try:
        return max(0, int(os.getenv("A30_SEARCH_DAILY_LIMIT", "20")))
    except ValueError:
        return 20


def get_provider(http: HttpFn | None = None) -> SearchProvider:
    name, key = provider_name(), os.getenv("A30_SEARCH_API_KEY") or ""
    if name == "ddg":
        return DuckDuckGoInstantAnswers(http)
    if name not in {"brave", "tavily"} or not key:
        raise SearchUnavailable("web search is off")
    kwargs: dict[str, Any] = {"http": http} if http else {}
    return BraveProvider(key, **kwargs) if name == "brave" else TavilyProvider(key, **kwargs)


def safe_error(exc: Exception) -> str:
    """Error text with the API key removed, for logs, audit and task results."""
    text = f"{type(exc).__name__}: {exc}"
    key = os.getenv("A30_SEARCH_API_KEY") or ""
    return text.replace(key, "[redacted]")[:300] if key else text[:300]

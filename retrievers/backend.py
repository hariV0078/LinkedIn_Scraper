import re
from typing import List, Set

from .duckduckgo.duckduckgo import Duckduckgo
from .exa.exa import ExaSearch
from .serpapi.serpapi import SerpApiSearch
from .serper.serper import SerperSearch
from .tavily.tavily_search import TavilySearch


PROFILE_URL_PATTERN = re.compile(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/in/[^/?#]+", re.IGNORECASE)


def _extract_linkedin_profile_url(raw_url: str) -> str:
    if not raw_url:
        return ""
    match = PROFILE_URL_PATTERN.search(raw_url)
    if not match:
        return ""
    return match.group(0).rstrip("/")


def _get_retriever(provider: str, query: str, query_domains=None):
    provider_key = (provider or "").strip().lower()

    provider_map = {
        "duckduckgo": Duckduckgo,
        "exa": ExaSearch,
        "serpapi": SerpApiSearch,
        "serper": SerperSearch,
        "tavily": TavilySearch,
    }

    retriever_cls = provider_map.get(provider_key)
    if not retriever_cls:
        raise ValueError(
            "Unsupported retriever provider: "
            f"{provider}. Supported providers: {', '.join(provider_map.keys())}"
        )

    return retriever_cls(query=query, query_domains=query_domains)


def search_linkedin_profiles(university_name: str, provider: str, max_results: int = 50) -> List[str]:
    query = f'site:linkedin.com/in "{university_name}"'
    retriever = _get_retriever(provider=provider, query=query, query_domains=["linkedin.com"])

    raw_results = retriever.search(max_results=max_results) or []

    urls: Set[str] = set()
    for item in raw_results:
        href = ""
        if isinstance(item, dict):
            href = item.get("href") or item.get("url") or ""
        elif isinstance(item, str):
            href = item

        profile_url = _extract_linkedin_profile_url(href)
        if profile_url:
            urls.add(profile_url)

    return list(urls)[:max_results]

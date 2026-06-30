import feedparser
import re
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup
from datetime import datetime, timezone
from typing import List, Dict
from config import TECH_SOURCES, BIZ_SOURCES, ACCOUNTS
from utils import setup_logger

logger = setup_logger("fetcher")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)


def _entry_datetime(entry) -> str:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        return datetime(*parsed[:6], tzinfo=timezone.utc).astimezone().isoformat(timespec="minutes")
    return entry.get("published", entry.get("updated", ""))


def fetch_rss(feed_url: str, source_name: str, max_items: int = 20, timeout: int = 20) -> List[Dict]:
    items = []
    try:
        resp = requests.get(
            feed_url,
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
        )
        resp.raise_for_status()
        feed = feedparser.parse(resp.content)
        for entry in feed.entries[:max_items]:
            title = entry.get("title", "").strip()
            link = entry.get("link", "")
            summary = entry.get("summary", entry.get("description", ""))
            published = entry.get("published", "")
            items.append({
                "source": source_name,
                "title": title,
                "url": link,
                "summary": BeautifulSoup(summary, "html.parser").get_text(strip=True),
                "published": published,
                "published_at": _entry_datetime(entry),
            })
        logger.info(f"RSS [{source_name}] 抓取 {len(items)} 条")
    except Exception as e:
        logger.warning(f"RSS [{source_name}] 抓取失败: {e}")
    return items


def fetch_source(source_key: str, source_cfg: Dict) -> List[Dict]:
    if source_cfg["type"] == "rss":
        return fetch_rss(
            source_cfg["url"],
            source_key,
            max_items=source_cfg.get("max_items", 20),
            timeout=source_cfg.get("timeout", 20),
        )
    return []


def fetch_sources(sources_dict: Dict[str, Dict]) -> List[Dict]:
    all_items = []
    if not sources_dict:
        return all_items
    workers = min(8, max(1, len(sources_dict)))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        future_map = {executor.submit(fetch_source, key, cfg): key for key, cfg in sources_dict.items()}
        for future in as_completed(future_map):
            try:
                all_items.extend(future.result())
            except Exception as exc:
                logger.warning(f"RSS [{future_map[future]}] 并发抓取失败: {exc}")
    return all_items


def fetch_account_news(account: str) -> List[Dict]:
    accts = ACCOUNTS
    cfg = accts.get(account, {})
    return fetch_sources(cfg.get("sources", {}))


def fetch_all_news() -> List[Dict]:
    all_sources = {}
    for acct_cfg in ACCOUNTS.values():
        all_sources.update(acct_cfg.get("sources", {}))
    return fetch_sources(all_sources)


def _keyword_tokens(keyword: str) -> List[str]:
    if not keyword:
        return []
    kw = keyword.lower().strip()
    tokens = set()
    for p in re.split(r"[,\s，、/\\;；]+", kw):
        p = p.strip()
        if p:
            tokens.add(p)
    for p in re.findall(r"[a-z0-9]+|[^\x00-\x7f]+", kw):
        p = p.strip()
        if len(p) >= 2 or re.fullmatch(r"[a-z0-9]+", p):
            tokens.add(p)
    return sorted(tokens, key=len, reverse=True)


def _relevance_score(keyword: str, tokens: List[str], item: Dict) -> float:
    title = (item.get("title", "") or "").lower()
    summary = (item.get("summary", "") or "").lower()
    source = (item.get("source", "") or "").lower()
    score = 0.0

    if keyword and keyword in title:
        score += 12
    if keyword and keyword in summary:
        score += 5

    for token in tokens:
        if token in title:
            score += 4 if len(token) >= 3 else 2
        if token in summary:
            score += 1.6 if len(token) >= 3 else 0.8
        if token in source:
            score += 0.8

    if item.get("published_at"):
        score += 0.6
    if len(summary) >= 80:
        score += 0.4
    return score


def search_by_keyword(keyword: str, items: List[Dict], limit: int = 15, min_score: float = 2.0) -> List[Dict]:
    if not keyword:
        return []
    kw = keyword.lower().strip()
    tokens = _keyword_tokens(kw)
    if not tokens:
        return []

    scored = []
    for item in items:
        score = _relevance_score(kw, tokens, item)
        if score >= min_score:
            copied = dict(item)
            copied["relevance_score"] = round(score, 2)
            scored.append(copied)

    scored.sort(key=lambda x: (x.get("relevance_score", 0), x.get("published_at", "")), reverse=True)
    matched = []
    seen = set()
    for m in scored:
        uid = m.get("url") or m.get("title", "")
        if uid not in seen:
            seen.add(uid)
            matched.append(m)
    return matched[:limit]


def fetch_tech_news() -> List[Dict]:
    return fetch_sources(TECH_SOURCES)


def fetch_biz_news() -> List[Dict]:
    return fetch_sources(BIZ_SOURCES)

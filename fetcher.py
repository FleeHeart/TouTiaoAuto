import feedparser
import requests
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


def fetch_rss(feed_url: str, source_name: str, max_items: int = 20) -> List[Dict]:
    items = []
    try:
        resp = requests.get(
            feed_url,
            headers={"User-Agent": USER_AGENT},
            timeout=20,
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
        return fetch_rss(source_cfg["url"], source_key)
    return []


def fetch_sources(sources_dict: Dict[str, Dict]) -> List[Dict]:
    all_items = []
    for key, cfg in sources_dict.items():
        items = fetch_source(key, cfg)
        all_items.extend(items)
    return all_items


def fetch_account_news(account: str) -> List[Dict]:
    accts = ACCOUNTS
    cfg = accts.get(account, {})
    sources = cfg.get("sources", {})
    items = fetch_sources(sources)
    # If account has biz_sources (科技商业), also fetch those
    biz = cfg.get("biz_sources")
    if biz:
        items.extend(fetch_sources(biz))
    return items


def fetch_tech_news() -> List[Dict]:
    return fetch_sources(TECH_SOURCES)


def fetch_biz_news() -> List[Dict]:
    return fetch_sources(BIZ_SOURCES)

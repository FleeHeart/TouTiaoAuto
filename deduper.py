import re
from typing import List, Dict
from utils import setup_logger

logger = setup_logger("deduper")


def normalize_title(title: str) -> str:
    t = title.lower().strip()
    t = re.sub(r"[^\w\u4e00-\u9fff]", "", t)
    return t


def deduplicate(items: List[Dict]) -> List[Dict]:
    seen = set()
    unique = []
    for item in items:
        if not item.get("title"):
            continue
        key = normalize_title(item["title"])[:50]
        if key and key not in seen:
            seen.add(key)
            unique.append(item)
    logger.info(f"去重: {len(items)} → {len(unique)}")
    return unique


def sort_by_relevance(items: List[Dict]) -> List[Dict]:
    def score(item: Dict):
        age = item.get("age_hours")
        freshness = 1000 - (age if isinstance(age, (int, float)) else 999)
        summary_len = min(len(item.get("summary", "")), 400)
        return (freshness, summary_len)

    return sorted(items, key=score, reverse=True)

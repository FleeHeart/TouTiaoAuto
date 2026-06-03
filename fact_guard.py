from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Dict, Iterable, List, Optional

import config
from utils import setup_logger

logger = setup_logger("fact_guard")


def parse_datetime(value: object) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip()
        try:
            dt = parsedate_to_datetime(text)
        except Exception:
            try:
                dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except Exception:
                return None

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone()


def normalize_published(item: Dict) -> Dict:
    dt = parse_datetime(item.get("published_at") or item.get("published"))
    copied = dict(item)
    if dt:
        copied["published_at"] = dt.isoformat(timespec="minutes")
        copied["published_display"] = dt.strftime("%Y-%m-%d %H:%M")
        copied["age_hours"] = round((datetime.now().astimezone() - dt).total_seconds() / 3600, 1)
    else:
        copied["published_at"] = ""
        copied["published_display"] = "未知"
        copied["age_hours"] = None
    return copied


def filter_current_items(items: Iterable[Dict], max_age_hours: Optional[int] = None) -> List[Dict]:
    if max_age_hours is None:
        max_age_hours = config.CURRENT_NEWS_MAX_AGE_HOURS
    item_list = list(items)
    current = []
    stale = 0
    unknown = 0

    for item in item_list:
        normalized = normalize_published(item)
        age = normalized.get("age_hours")
        if age is None:
            unknown += 1
            if not config.REQUIRE_PUBLISHED_TIME:
                current.append(normalized)
            continue
        if age <= max_age_hours:
            current.append(normalized)
        else:
            stale += 1

    logger.info(
        f"时效过滤: 输入 {len(item_list)} 条，"
        f"保留 {len(current)} 条，过期 {stale} 条，时间未知 {unknown} 条"
    )
    return current


def build_evidence_pack(items: List[Dict], limit: int = 24) -> str:
    lines = []
    for i, item in enumerate(items[:limit], 1):
        title = item.get("title", "").strip()
        source = item.get("source", "").strip()
        url = item.get("url", "").strip()
        published = item.get("published_display") or item.get("published_at") or "未知"
        summary = item.get("summary", "").strip().replace("\n", " ")
        if len(summary) > 260:
            summary = summary[:260] + "..."
        lines.append(
            f"{i}. 标题：{title}\n"
            f"   来源：{source}\n"
            f"   发布时间：{published}\n"
            f"   链接：{url}\n"
            f"   摘要：{summary}"
        )
    return "\n\n".join(lines)


def build_source_appendix(items: List[Dict], limit: int = 12) -> str:
    rows = []
    for item in items[:limit]:
        title = item.get("title", "").strip()
        source = item.get("source", "").strip()
        published = item.get("published_display") or "未知"
        url = item.get("url", "").strip()
        rows.append(f"- [{source}] {title}（{published}）{url}")
    return "\n".join(rows)

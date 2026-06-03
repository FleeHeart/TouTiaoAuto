import os
from dotenv import load_dotenv

load_dotenv(override=True)

API_KEY = os.getenv("API_KEY", "")
BASE_URL = os.getenv("BASE_URL", "https://agent.uumit.com/v1")
MODEL = os.getenv("MODEL", "deepseek-v4-pro")
FEISHU_WEBHOOK = os.getenv("FEISHU_WEBHOOK", "")

LOG_DIR = os.path.join(os.path.dirname(__file__), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

# Only use fresh items when the article claims to be based on "today's" news.
CURRENT_NEWS_MAX_AGE_HOURS = int(os.getenv("CURRENT_NEWS_MAX_AGE_HOURS", "36"))
REQUIRE_PUBLISHED_TIME = os.getenv("REQUIRE_PUBLISHED_TIME", "true").lower() == "true"

# Optional author profile. Put your recurring angles, sentence habits, and taboos here
# so the draft becomes a writing assistant for your own judgement, not a generic voice.
AUTHOR_STYLE = os.getenv(
    "AUTHOR_STYLE",
    "观点直接，先给判断再讲原因；关心普通人的选择、成本和风险；少用空话和宏大口号。",
)

# Lightweight platform safety guard. This is not for bypassing any detector; it keeps
# drafts closer to factual, reviewable, original human-in-the-loop commentary.
ENABLE_REVIEW_PASS = os.getenv("ENABLE_REVIEW_PASS", "true").lower() == "true"


def reload_settings():
    load_dotenv(override=True)
    globals()["API_KEY"] = os.getenv("API_KEY", "")
    globals()["BASE_URL"] = os.getenv("BASE_URL", "https://agent.uumit.com/v1")
    globals()["MODEL"] = os.getenv("MODEL", "deepseek-v4-pro")
    globals()["FEISHU_WEBHOOK"] = os.getenv("FEISHU_WEBHOOK", "")
    globals()["CURRENT_NEWS_MAX_AGE_HOURS"] = int(os.getenv("CURRENT_NEWS_MAX_AGE_HOURS", "36"))
    globals()["REQUIRE_PUBLISHED_TIME"] = os.getenv("REQUIRE_PUBLISHED_TIME", "true").lower() == "true"
    globals()["AUTHOR_STYLE"] = os.getenv(
        "AUTHOR_STYLE",
        "观点直接，先给判断再讲原因；关心普通人的选择、成本和风险；少用空话和宏大口号。",
    )
    globals()["ENABLE_REVIEW_PASS"] = os.getenv("ENABLE_REVIEW_PASS", "true").lower() == "true"

TECH_SOURCES = {
    "36kr": {
        "type": "rss",
        "url": "https://36kr.com/feed",
    },
    "huxiu": {
        "type": "rss",
        "url": "https://www.huxiu.com/rss/0.xml",
    },
    "pingwest": {
        "type": "rss",
        "url": "https://www.pingwest.com/feed",
    },
    "jiqizhixin": {
        "type": "rss",
        "url": "https://www.jiqizhixin.com/rss",
    },
    "hackernews": {
        "type": "rss",
        "url": "https://news.ycombinator.com/rss",
    },
    "techcrunch": {
        "type": "rss",
        "url": "https://techcrunch.com/feed/",
    },
}

BIZ_SOURCES = {
    "36kr_biz": {
        "type": "rss",
        "url": "https://36kr.com/feed",
    },
    "chinanews_finance": {
        "type": "rss",
        "url": "https://www.chinanews.com.cn/rss/finance.xml",
    },
    "yicai": {
        "type": "rss",
        "url": "https://www.yicai.com/feed",
    },
    "caixin": {
        "type": "rss",
        "url": "https://www.caixin.com/feed",
    },
    "reuters_cn": {
        "type": "rss",
        "url": "https://cn.reuters.com/rss",
    },
    "latepost": {
        "type": "rss",
        "url": "https://www.latepost.com/feed",
    },
}

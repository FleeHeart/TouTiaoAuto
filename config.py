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
    "36kr": {"type": "rss", "url": "https://36kr.com/feed"},
    "huxiu": {"type": "rss", "url": "https://feedx.net/rss/huxiu.xml"},
    "tmtpost": {"type": "rss", "url": "https://www.tmtpost.com/rss"},
    "sspai": {"type": "rss", "url": "https://sspai.com/feed"},
    "hackernews": {"type": "rss", "url": "https://news.ycombinator.com/rss"},
    "techcrunch": {"type": "rss", "url": "https://techcrunch.com/feed/"},
}

BIZ_SOURCES = {
    "36kr_biz": {"type": "rss", "url": "https://36kr.com/feed"},
    "chinanews_finance": {"type": "rss", "url": "https://www.chinanews.com.cn/rss/finance.xml"},
    "wallstreetcn": {"type": "rss", "url": "https://dedicated.wallstreetcn.com/rss.xml"},
    "thepaper": {"type": "rss", "url": "https://plink.anyfeeder.com/thepaper"},
    "jiemian": {"type": "rss", "url": "https://plink.anyfeeder.com/jiemian/news"},
}

MOVIE_SOURCES = {
    "douban_movie": {"type": "rss", "url": "https://feedx.net/rss/douban_movie.xml"},
    "netease_ent": {"type": "rss", "url": "https://www.163.com/rss/ent.xml"},
    "sina_ent": {"type": "rss", "url": "https://feedx.net/rss/sina_ent.xml"},
    "zhihu_daily": {"type": "rss", "url": "https://plink.anyfeeder.com/zhihu/daily"},
}

PSYCH_SOURCES = {
    "guokr": {"type": "rss", "url": "https://www.guokr.com/rss"},
    "huanqiukexue": {"type": "rss", "url": "https://feedx.net/rss/huanqiukexue.xml"},
    "sciencenet": {"type": "rss", "url": "https://www.sciencenet.cn/xml/rss.xml"},
    "sspai": {"type": "rss", "url": "https://sspai.com/feed"},
}

ACCOUNTS = {
    "科技商业": {
        "sources": TECH_SOURCES,
        "biz_sources": BIZ_SOURCES,
        "system_prompt_key": "tech_biz",
        "image_prompt_key": "tech_biz",
        "enable_review": True,
        "feishu_title": "🌅 科技商业头条",
        "max_age_hours": 36,
        "require_published_time": True,
    },
    "影评综艺": {
        "sources": MOVIE_SOURCES,
        "biz_sources": None,
        "system_prompt_key": "movie",
        "image_prompt_key": "movie",
        "enable_review": False,
        "feishu_title": "🎬 影评综艺推荐",
        "max_age_hours": 72,
        "require_published_time": False,
    },
    "心理科普": {
        "sources": PSYCH_SOURCES,
        "biz_sources": None,
        "system_prompt_key": "psych",
        "image_prompt_key": "psych",
        "enable_review": True,
        "feishu_title": "🧠 心理学科普",
        "max_age_hours": 72,
        "require_published_time": False,
    },
}

# Keep legacy mapping for morning.py / evening.py backward compat
LEGACY_SESSION_MAP = {
    "科技": {"account": "科技商业", "sources_key": "sources"},
    "商业": {"account": "科技商业", "sources_key": "biz_sources"},
}

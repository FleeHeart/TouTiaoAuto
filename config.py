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
    "36kr": {"type": "rss", "url": "https://36kr.com/feed", "max_items": 40},
    "tmtpost": {"type": "rss", "url": "https://www.tmtpost.com/rss", "max_items": 40},
    "sspai": {"type": "rss", "url": "https://sspai.com/feed", "max_items": 30},
    "techcrunch": {"type": "rss", "url": "https://techcrunch.com/feed/", "max_items": 30},
    "ifanr": {"type": "rss", "url": "https://www.ifanr.com/feed", "max_items": 30},
    "ithome": {"type": "rss", "url": "https://www.ithome.com/rss/", "max_items": 50},
    "oschina": {"type": "rss", "url": "https://www.oschina.net/news/rss", "max_items": 40},
    "solidot": {"type": "rss", "url": "https://www.solidot.org/index.rss", "max_items": 30},
    "infoq": {"type": "rss", "url": "https://www.infoq.cn/feed", "max_items": 30},
    "pingwest": {"type": "rss", "url": "https://www.pingwest.com/feed", "timeout": 6},
    "geekpark": {"type": "rss", "url": "https://www.geekpark.net/rss", "timeout": 6},
    "zhihu_hot": {"type": "rss", "url": "https://rsshub.app/zhihu/hotlist", "timeout": 6},
}

BIZ_SOURCES = {
    "36kr_biz": {"type": "rss", "url": "https://36kr.com/feed", "max_items": 40},
    "chinanews_finance": {"type": "rss", "url": "https://www.chinanews.com.cn/rss/finance.xml", "max_items": 40},
    "wallstreetcn": {"type": "rss", "url": "https://dedicated.wallstreetcn.com/rss.xml", "max_items": 40},
    "thepaper": {"type": "rss", "url": "https://plink.anyfeeder.com/thepaper", "max_items": 40},
    "jiemian": {"type": "rss", "url": "https://plink.anyfeeder.com/jiemian/news", "max_items": 30},
}

MOVIE_SOURCES = {
    "douban_hot": {"type": "rss", "url": "https://rsshub.rssforever.com/douban/list/movie_real_time_hotest"},
    "sina_film": {"type": "rss", "url": "http://rss.sina.com.cn/ent/film/focus7.xml"},
    "sina_ent": {"type": "rss", "url": "http://rss.sina.com.cn/ent/hot_roll.xml"},
    "zhihu_daily": {"type": "rss", "url": "https://plink.anyfeeder.com/zhihu/daily"},
}

PSYCH_SOURCES = {
    "huanqiukexue": {"type": "rss", "url": "https://www.huanqiukexue.com/feed/"},
    "sciencenet": {"type": "rss", "url": "https://www.sciencenet.cn/xml/news-0.aspx"},
    "sspai": {"type": "rss", "url": "https://sspai.com/feed"},
    "thepaper_science": {"type": "rss", "url": "https://plink.anyfeeder.com/thepaper"},
}

HOT_SOURCES = {
    "chinanews_scroll": {"type": "rss", "url": "https://www.chinanews.com.cn/rss/scroll-news.xml", "max_items": 40},
    "chinanews_world": {"type": "rss", "url": "https://www.chinanews.com.cn/rss/world.xml", "max_items": 30},
    "chinanews_sports": {"type": "rss", "url": "https://www.chinanews.com.cn/rss/sports.xml", "max_items": 30},
    "sina_news": {"type": "rss", "url": "http://rss.sina.com.cn/news/marquee/ddt.xml", "max_items": 40},
    "sina_world": {"type": "rss", "url": "http://rss.sina.com.cn/news/world/focus15.xml", "max_items": 30},
}

ACCOUNTS = {
    "科技": {
        "sources": {**TECH_SOURCES, **BIZ_SOURCES},
        "system_prompt_key": "tech",
        "image_prompt_key": "tech",
        "enable_review": True,
        "feishu_title": "🌅 科技头条",
        "max_age_hours": 36,
        "require_published_time": True,
    },
    "商业": {
        "sources": {**TECH_SOURCES, **BIZ_SOURCES},
        "system_prompt_key": "biz",
        "image_prompt_key": "biz",
        "enable_review": True,
        "feishu_title": "🌅 商业头条",
        "max_age_hours": 36,
        "require_published_time": True,
    },
    "影评": {
        "sources": MOVIE_SOURCES,
        "system_prompt_key": "movie",
        "image_prompt_key": "movie",
        "enable_review": False,
        "feishu_title": "🎬 影评推荐",
        "max_age_hours": 72,
        "require_published_time": False,
    },
    "综艺": {
        "sources": MOVIE_SOURCES,
        "system_prompt_key": "variety",
        "image_prompt_key": "variety",
        "enable_review": False,
        "feishu_title": "🎬 综艺推荐",
        "max_age_hours": 72,
        "require_published_time": False,
    },
    "娱乐热点": {
        "sources": MOVIE_SOURCES,
        "system_prompt_key": "ent_hot",
        "image_prompt_key": "ent_hot",
        "enable_review": True,
        "feishu_title": "🎭 娱乐热点",
        "max_age_hours": 72,
        "require_published_time": False,
    },
    "心理科普": {
        "sources": PSYCH_SOURCES,
        "system_prompt_key": "psych",
        "image_prompt_key": "psych",
        "enable_review": True,
        "feishu_title": "🧠 心理学科普",
        "max_age_hours": 72,
        "require_published_time": False,
    },
    "泛热点": {
        "sources": HOT_SOURCES,
        "system_prompt_key": "hot",
        "image_prompt_key": "hot",
        "enable_review": True,
        "feishu_title": "🔥 泛热点话题",
        "max_age_hours": 36,
        "require_published_time": False,
    },
    "热点": {
        "sources": HOT_SOURCES,
        "system_prompt_key": "hot",
        "image_prompt_key": "hot",
        "enable_review": True,
        "feishu_title": "🔥 泛热点话题",
        "max_age_hours": 36,
        "require_published_time": False,
    },
}

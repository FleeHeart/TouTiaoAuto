from fetcher import fetch_tech_news
from deduper import deduplicate
from processor import generate_draft
from image_prompt import generate_image_prompts
from notifier import send_feishu
from utils import setup_logger

logger = setup_logger("morning")


def run():
    logger.info("===== 早间科技版块 开始 =====")

    items = fetch_tech_news()
    items = deduplicate(items)
    if not items:
        logger.warning("无有效信息，跳过")
        return

    draft = generate_draft(items, "科技")
    if draft.startswith("【错误】"):
        logger.error(draft)
        return

    prompts = generate_image_prompts(draft)
    full_content = draft + "\n\n---\n\n" + prompts
    send_feishu(full_content, "🌅 早间科技头条草稿")
    logger.info("===== 早间科技版块 完成 =====")


if __name__ == "__main__":
    run()

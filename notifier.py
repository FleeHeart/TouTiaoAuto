import requests
import json
import config
from utils import setup_logger

logger = setup_logger("notifier")


def send_feishu(content: str, title: str = "") -> bool:
    if not config.FEISHU_WEBHOOK:
        logger.warning("未配置 FEISHU_WEBHOOK，跳过推送。草稿内容已保存到本地文件。")
        _save_local(content, title)
        return False
    try:
        payload = {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "title": {"tag": "plain_text", "content": title or "今日头条草稿"},
                    "template": "blue",
                },
                "elements": [
                    {"tag": "markdown", "content": content[:20000]},
                ],
            },
        }
        resp = requests.post(
            config.FEISHU_WEBHOOK,
            json=payload,
            timeout=15,
        )
        if resp.status_code == 200:
            logger.info("飞书推送成功")
            return True
        else:
            logger.warning(f"飞书推送失败: {resp.status_code} {resp.text}")
            _save_local(content, title)
            return False
    except Exception as e:
        logger.error(f"飞书推送异常: {e}")
        _save_local(content, title)
        return False


def _save_local(content: str, title: str):
    import os
    from datetime import datetime

    out_dir = os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(out_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    safe_title = "".join(c for c in title if c.isalnum() or c in " _-")[:30]
    fname = f"{ts}_{safe_title}.md" if safe_title else f"{ts}.md"
    path = os.path.join(out_dir, fname)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    logger.info(f"草稿已保存到本地: {path}")

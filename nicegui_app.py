import asyncio
import os
from datetime import datetime
from pathlib import Path

from dotenv import dotenv_values
from nicegui import ui

import config
from deduper import deduplicate
from fetcher import fetch_biz_news, fetch_tech_news
from image_prompt import generate_image_prompts
from notifier import send_feishu
from processor import generate_article_bundle

ROOT = Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env"
OUTPUT_DIR = ROOT / "output" / "nicegui"


def read_env():
    return dotenv_values(ENV_PATH)


def write_env(updates):
    lines = ENV_PATH.read_text(encoding="utf-8-sig").splitlines() if ENV_PATH.exists() else []
    seen = set()
    out = []
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            out.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in updates:
            out.append(f"{key}={updates[key]}")
            seen.add(key)
        else:
            out.append(line)
    for key, value in updates.items():
        if key not in seen:
            out.append(f"{key}={value}")
    ENV_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")


def save_outputs(topic, bundle, image_prompts):
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = OUTPUT_DIR / f"{ts}_{topic}"
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "01_初稿.md": bundle["draft"],
        "02_审校修订终版.md": bundle["final"],
        "03_审查与修订意见.md": bundle.get("revision_notes", ""),
        "04_发布前自检清单.md": bundle["checklist"],
        "05_来源核验.md": bundle.get("sources", ""),
    }
    if image_prompts:
        files["06_封面与配图建议.md"] = image_prompts
    combined = (
        "# 初稿\n\n"
        + bundle["draft"]
        + "\n\n---\n\n# 审校修订终版\n\n"
        + bundle["final"]
        + "\n\n---\n\n# 审查与修订意见\n\n"
        + bundle.get("revision_notes", "")
        + "\n\n---\n\n# 发布前自检清单\n\n"
        + bundle["checklist"]
        + "\n\n---\n\n# 来源核验\n\n"
        + bundle.get("sources", "")
    )
    if image_prompts:
        combined += "\n\n---\n\n# 封面与配图建议\n\n" + image_prompts
    files["00_完整结果.md"] = combined
    for name, content in files.items():
        (out_dir / name).write_text(content or "", encoding="utf-8")
    return out_dir, combined


def split_log_line(text):
    return f"[{datetime.now().strftime('%H:%M:%S')}] {text}"


cfg = read_env()
state = {"running": False, "output_dir": None}

ui.add_head_html("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
:root {
  --page: #080b14;
  --panel: rgba(19, 25, 42, 0.72);
  --panel-strong: rgba(28, 36, 61, 0.82);
  --line: rgba(162, 179, 255, 0.18);
  --text: #edf3ff;
  --muted: #9da9c4;
  --cyan: #2ee8ff;
  --violet: #a855f7;
}
body {
  font-family: Inter, "Microsoft YaHei UI", sans-serif;
  background:
    radial-gradient(circle at 12% 8%, rgba(168,85,247,.28), transparent 30%),
    radial-gradient(circle at 88% 0%, rgba(34,211,238,.22), transparent 34%),
    linear-gradient(135deg, #070912 0%, #10162a 48%, #08111f 100%);
  color: var(--text);
}
.glass {
  background: var(--panel);
  border: 1px solid var(--line);
  box-shadow: inset 0 1px 0 rgba(255,255,255,.08), 0 24px 80px rgba(0,0,0,.35);
  backdrop-filter: blur(18px);
  border-radius: 8px;
}
.result-box {
  min-height: 570px;
  max-height: 72vh;
  overflow: auto;
  background: rgba(7,10,20,.64);
  border: 1px solid rgba(162,179,255,.16);
  border-radius: 8px;
  padding: 18px;
}
.dense-box {
  min-height: 600px;
  max-height: 74vh;
  overflow: auto;
  background: rgba(7,10,20,.64);
  border: 1px solid rgba(162,179,255,.16);
  border-radius: 8px;
  padding: 14px;
}
.q-field__control, .q-textarea .q-field__control {
  background: rgba(9,13,26,.72) !important;
}
.q-field__native, .q-field__label, .q-checkbox__label, .q-radio__label {
  color: #edf3ff !important;
}
.q-tab { color: #aeb8d4; }
.q-tab--active { color: #ffffff; }
.accent-button {
  background: linear-gradient(135deg, var(--violet), var(--cyan)) !important;
  color: #07111f !important;
  font-weight: 800 !important;
}
.top-shell {
  position: sticky;
  top: 0;
  z-index: 10;
}
.toolbar-card {
  background: rgba(14, 19, 34, .72);
  border: 1px solid var(--line);
  backdrop-filter: blur(18px);
  border-radius: 8px;
  box-shadow: 0 18px 60px rgba(0,0,0,.24);
}
.config-dialog {
  width: min(760px, 92vw);
  max-height: 86vh;
  overflow: auto;
  background: rgba(16, 22, 38, .94);
  border: 1px solid var(--line);
  backdrop-filter: blur(20px);
  border-radius: 8px;
}
.compare-title {
  color: #f8fbff;
  letter-spacing: 0;
}
.compare-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 16px;
  align-items: stretch;
}
@media (max-width: 960px) {
  .compare-grid {
    grid-template-columns: 1fr;
  }
}
.muted {
  color: var(--muted);
}
a { color: #67e8f9; }
</style>
""")


def log(message):
    log_area.value = (log_area.value + "\n" if log_area.value else "") + split_log_line(message)


def save_config(notify=True):
    try:
        int(max_age.value)
    except Exception:
        ui.notify("今日新闻窗口必须是数字", type="negative")
        return False
    write_env({
        "API_KEY": (api_key.value or "").strip(),
        "BASE_URL": (base_url.value or "").strip(),
        "MODEL": (model.value or "").strip(),
        "FEISHU_WEBHOOK": (webhook.value or "").strip(),
        "CURRENT_NEWS_MAX_AGE_HOURS": str(max_age.value).strip(),
        "REQUIRE_PUBLISHED_TIME": str(bool(require_time.value)).lower(),
        "ENABLE_REVIEW_PASS": str(bool(review_pass.value)).lower(),
        "AUTHOR_STYLE": (author_style.value or "").strip().replace("\n", " "),
    })
    config.reload_settings()
    log("配置已保存")
    if notify:
        ui.notify("配置已保存到 .env", type="positive")
    return True


def generation_job(options):
    topic = options["topic"]
    items = fetch_tech_news() if topic == "科技" else fetch_biz_news()
    items = deduplicate(items)
    bundle = generate_article_bundle(items, topic)
    image_prompts = generate_image_prompts(bundle["final"]) if options["make_images"] else ""
    out_dir, combined = save_outputs(topic, bundle, image_prompts)
    feishu_result = None
    if options["send_feishu"]:
        feishu_result = send_feishu(combined, f"{topic}头条草稿")
    return {
        "items_count": len(items),
        "bundle": bundle,
        "image_prompts": image_prompts,
        "out_dir": out_dir,
        "feishu_result": feishu_result,
    }


async def start_generation():
    if state["running"]:
        return
    if not save_config(notify=False):
        return
    state["running"] = True
    run_button.disable()
    spinner.visible = True
    status_badge.text = "生成中"
    status_badge.classes("bg-cyan-5 text-black")
    log_area.value = ""
    for box in [draft_md, final_md, compare_draft_md, compare_final_md, revision_md, checklist_md, image_md, sources_md]:
        box.content = ""

    options = {
        "topic": topic.value,
        "make_images": bool(make_images.value),
        "send_feishu": bool(send_to_feishu.value),
    }
    log(f"开始生成：{options['topic']}版块")
    try:
        result = await asyncio.to_thread(generation_job, options)
        bundle = result["bundle"]
        draft_md.content = bundle["draft"]
        final_md.content = bundle["final"]
        compare_draft_md.content = bundle["draft"]
        compare_final_md.content = bundle["final"]
        revision_md.content = bundle.get("revision_notes", "")
        checklist_md.content = bundle["checklist"]
        sources_md.content = bundle.get("sources", "")
        image_md.content = result["image_prompts"] or "未生成封面与配图建议。"
        state["output_dir"] = str(result["out_dir"])
        log(f"抓取并去重后 {result['items_count']} 条")
        log(f"已保存到：{result['out_dir']}")
        if result["feishu_result"] is True:
            log("飞书推送成功")
        elif result["feishu_result"] is False:
            log("飞书未推送成功，已保存本地")
        status_badge.text = "完成"
        status_badge.classes("bg-green-5 text-black")
        ui.notify("生成完成", type="positive")
    except Exception as exc:
        status_badge.text = "失败"
        status_badge.classes("bg-red-5 text-white")
        log(f"错误：{exc}")
        ui.notify(str(exc), type="negative")
    finally:
        spinner.visible = False
        run_button.enable()
        state["running"] = False


def open_output_dir():
    target = state["output_dir"] or str(OUTPUT_DIR)
    Path(target).mkdir(parents=True, exist_ok=True)
    os.startfile(target)


with ui.dialog() as config_dialog:
    with ui.card().classes("config-dialog p-5 gap-4"):
        with ui.row().classes("w-full items-center justify-between"):
            with ui.column().classes("gap-0"):
                ui.label("系统配置").classes("text-xl font-extrabold")
                ui.label("密钥、模型、事实审校和作者风格").classes("text-sm muted")
            ui.button(icon="close", on_click=config_dialog.close).props("flat round")
        with ui.grid(columns=2).classes("w-full gap-4"):
            api_key = ui.input("API Key", value=cfg.get("API_KEY", ""), password=True, password_toggle_button=True).classes("w-full")
            webhook = ui.input("飞书 Webhook", value=cfg.get("FEISHU_WEBHOOK", ""), password=True, password_toggle_button=True).classes("w-full")
            base_url = ui.input("Base URL", value=cfg.get("BASE_URL", "https://agent.uumit.com/v1")).classes("w-full")
            model = ui.input("模型", value=cfg.get("MODEL", "deepseek-v4-pro")).classes("w-full")
            max_age = ui.input("今日新闻窗口（小时）", value=cfg.get("CURRENT_NEWS_MAX_AGE_HOURS", "36")).classes("w-full")
        with ui.row().classes("w-full gap-5"):
            require_time = ui.checkbox("要求新闻必须有发布时间", value=cfg.get("REQUIRE_PUBLISHED_TIME", "true").lower() == "true")
            review_pass = ui.checkbox("启用二次事实审校", value=cfg.get("ENABLE_REVIEW_PASS", "true").lower() == "true")
        author_style = ui.textarea("作者风格", value=cfg.get("AUTHOR_STYLE", "")).classes("w-full").props("rows=8")
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("取消", on_click=config_dialog.close).props("outline")
            ui.button("保存配置", on_click=lambda: (save_config(True), config_dialog.close())).classes("accent-button")

with ui.column().classes("w-full min-h-screen p-5 gap-4"):
    with ui.column().classes("top-shell gap-3"):
        with ui.row().classes("w-full items-center justify-between"):
            with ui.column().classes("gap-0"):
                ui.label("TouTiaoAuto").classes("text-3xl font-extrabold tracking-wide")
                ui.label("事实核验、时效过滤、分版输出的本地创作台").classes("text-sm text-blue-grey-2")
            with ui.row().classes("items-center gap-3"):
                status_badge = ui.badge("就绪").classes("bg-blue-grey-7 text-white px-3 py-2")
                spinner = ui.spinner("dots", size="lg", color="cyan")
                spinner.visible = False

        with ui.row().classes("toolbar-card w-full items-center justify-between p-3 gap-4"):
            with ui.row().classes("items-center gap-5"):
                topic = ui.radio(["科技", "商业"], value="科技").props("inline dense")
                make_images = ui.checkbox("封面与配图建议", value=True)
                send_to_feishu = ui.checkbox("推送飞书", value=bool(cfg.get("FEISHU_WEBHOOK", "")))
            with ui.row().classes("items-center gap-2"):
                ui.button("配置", icon="settings", on_click=config_dialog.open).props("outline")
                ui.button("输出文件夹", icon="folder_open", on_click=open_output_dir).props("outline")
                run_button = ui.button("开始生成", icon="play_arrow", on_click=start_generation).classes("accent-button")

    with ui.card().classes("glass w-full p-0 overflow-hidden"):
        with ui.tabs().classes("w-full") as tabs:
            tab_compare = ui.tab("初稿 vs 终版")
            tab_draft = ui.tab("初稿")
            tab_final = ui.tab("审校终版")
            tab_revision = ui.tab("审查意见")
            tab_check = ui.tab("自检清单")
            tab_sources = ui.tab("来源核验")
            tab_images = ui.tab("封面与配图")
            tab_log = ui.tab("运行日志")
        with ui.tab_panels(tabs, value=tab_compare).classes("w-full bg-transparent"):
            with ui.tab_panel(tab_compare):
                with ui.element("div").classes("compare-grid w-full"):
                    with ui.column().classes("gap-2"):
                        with ui.row().classes("w-full items-center justify-between"):
                            ui.label("初稿").classes("compare-title font-bold text-lg")
                            ui.badge("AI 初始写作").classes("bg-purple-5 text-white")
                        compare_draft_md = ui.markdown("").classes("dense-box w-full")
                    with ui.column().classes("gap-2"):
                        with ui.row().classes("w-full items-center justify-between"):
                            ui.label("审校修订终版").classes("compare-title font-bold text-lg")
                            ui.badge("事实审校后").classes("bg-cyan-5 text-black")
                        compare_final_md = ui.markdown("").classes("dense-box w-full")
            with ui.tab_panel(tab_draft):
                draft_md = ui.markdown("").classes("result-box w-full")
            with ui.tab_panel(tab_final):
                final_md = ui.markdown("").classes("result-box w-full")
            with ui.tab_panel(tab_revision):
                revision_md = ui.markdown("").classes("result-box w-full")
            with ui.tab_panel(tab_check):
                checklist_md = ui.markdown("").classes("result-box w-full")
            with ui.tab_panel(tab_sources):
                sources_md = ui.markdown("").classes("result-box w-full")
            with ui.tab_panel(tab_images):
                image_md = ui.markdown("").classes("result-box w-full")
            with ui.tab_panel(tab_log):
                log_area = ui.textarea(value="").classes("w-full").props("readonly rows=27")


if __name__ in {"__main__", "__mp_main__"}:
    ui.run(title="TouTiaoAuto", host="127.0.0.1", port=8088, reload=False)

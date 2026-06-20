import asyncio
import os
import re
from datetime import datetime
from pathlib import Path

from dotenv import dotenv_values
from nicegui import ui

import config
from deduper import deduplicate
from fetcher import fetch_account_news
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


def save_outputs(account, bundle, image_prompts):
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = OUTPUT_DIR / f"{ts}_{account}"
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


def _break_fields(text: str) -> str:
    lines = text.split("\n")
    out = []
    for i, line in enumerate(lines):
        if i > 0 and line.startswith("**") and not lines[i - 1].strip() == "":
            out.append("")
        out.append(line)
    return "\n".join(out)


def extract_image_note(content: str) -> str | None:
    m = re.search(r'\*\*图片说明\*\*[：:]\s*(.+?)(?:\n\s*\n|\n\*\*|\n---|\Z)', content, re.DOTALL)
    if m:
        return m.group(1).strip()
    return None


def parse_image_sections(text: str):
    if not text or text.startswith("【错误】"):
        return [{"title": "封面与配图", "content": text}]
    blocks = re.split(r"\n---+\n", text)
    results = []
    for block in blocks:
        block = block.strip()
        if not block or block == "---":
            continue
        if block.startswith("## 文中配图"):
            sub_blocks = re.split(r"(?=🖼️)", block)
            for sub in sub_blocks:
                sub = sub.strip()
                if not sub or sub == "## 文中配图":
                    continue
                if sub.startswith("🖼️"):
                    m = re.match(r"🖼️\s+(.+?)(?:\n|$)", sub)
                    title = "文中配图 — " + m.group(1).strip() if m else "文中配图"
                    results.append({"title": title, "content": _break_fields(sub)})
                else:
                    results.append({"title": "文中配图", "content": _break_fields(sub)})
        else:
            title_match = re.match(r"##\s+(.+?)(?:\n|$)", block)
            title = title_match.group(1).strip() if title_match else "配图"
            results.append({"title": title, "content": _break_fields(block)})
    return results if results else [{"title": "封面与配图", "content": text}]


def make_copy_button(source, label="复制", text=None):
    def do_copy():
        t = text if text is not None else (source.content if hasattr(source, 'content') else source.value)
        if t:
            ui.clipboard.write(t)
        else:
            ui.notify("无内容可复制", type="warning")
    btn = ui.button(label, icon="content_copy", on_click=do_copy)
    btn.props("flat dense size=sm")
    btn.classes("copy-btn")
    return btn


cfg = read_env()
state = {"running": False, "output_dir": None}

ui.add_head_html("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:opsz,wght@14..32,400;14..32,500;14..32,600;14..32,700;14..32,800&display=swap');
:root {
  --bg-base: #0c1024;
  --bg-surface: #151d38;
  --bg-raised: #1d2748;
  --border-base: #28304d;
  --border-light: #1e2642;
  --text-primary: #e4e9ff;
  --text-secondary: #8b95b8;
  --text-muted: #5a6590;
  --accent: #7c5cfc;
  --accent-hover: #9371ff;
  --accent-subtle: rgba(124,92,252,0.12);
  --green: #34d399;
  --red: #f87171;
  --cyan: #22d3ee;
  --radius-sm: 6px;
  --radius-md: 10px;
  --radius-lg: 12px;
}
* { box-sizing: border-box; }
html, body {
  margin: 0; padding: 0;
  width: 100%;
  overflow-x: hidden;
  font-family: Inter, "Microsoft YaHei UI", system-ui, sans-serif;
  background: var(--bg-base);
  color: var(--text-primary);
  min-height: 100vh;
  -webkit-font-smoothing: antialiased;
}
.page-wrap { width: 100%; max-width: 1400px; padding: 16px 24px; margin: 0 auto; }

/* Toolbar */
.toolbar-bar {
  background: var(--bg-surface);
  border: 1px solid var(--border-base);
  border-radius: var(--radius-md);
}
.toolbar-bar .q-radio__label,
.toolbar-bar .q-checkbox__label { color: var(--text-primary) !important; font-size: 14px; }

/* Tab card */
.tab-card {
  background: var(--bg-surface);
  border: 1px solid var(--border-base);
  border-radius: var(--radius-md);
  overflow: hidden;
}

/* Tabs */
.q-tab {
  color: var(--text-secondary) !important;
  text-transform: none;
  font-weight: 500;
  letter-spacing: 0;
  min-height: 40px;
  padding: 6px 14px;
  transition: color 0.15s, background 0.15s;
  border-radius: var(--radius-sm) var(--radius-sm) 0 0;
}
.q-tab:hover { color: var(--text-primary) !important; background: var(--accent-subtle); }
.q-tab--active { color: #fff !important; background: var(--accent-subtle); }
.q-tab--active .q-tab__indicator {
  background: var(--accent);
  height: 2px;
}

/* Tab panels */
.q-tab-panel { padding: 16px 0; }

/* Result markdown boxes */
.result-box {
  width: 100%;
  min-height: 260px;
  max-height: 60vh;
  overflow-y: auto;
  overflow-x: hidden;
  background: #0a0e1e;
  border: 1px solid var(--border-light);
  border-radius: var(--radius-sm);
  padding: 16px 18px;
  word-wrap: break-word;
  overflow-wrap: break-word;
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.7;
  font-size: 14px;
}
.result-box::-webkit-scrollbar { width: 5px; }
.result-box::-webkit-scrollbar-track { background: transparent; }
.result-box::-webkit-scrollbar-thumb { background: var(--border-base); border-radius: 4px; }
.result-box pre, .result-box code {
  white-space: pre-wrap;
  word-break: break-all;
  max-width: 100%;
  font-size: 13px;
  background: rgba(255,255,255,0.04);
  border-radius: 3px;
  padding: 0 4px;
}
.result-box img { max-width: 100%; height: auto; border-radius: 4px; }
.result-box p, .result-box li { max-width: 100%; }
.result-box p { margin: 0.15em 0; }
.result-box h1, .result-box h2, .result-box h3, .result-box h4 { margin: 0.6em 0 0.2em 0; }

.compare-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 20px;
  width: 100%;
}
@media (max-width: 960px) {
  .compare-grid { grid-template-columns: 1fr; }
}

/* Image prompt cards */
.image-card {
  background: #0a0e1e;
  border: 1px solid var(--border-light);
  border-radius: var(--radius-sm);
  padding: 16px 18px;
  word-wrap: break-word;
  overflow-wrap: break-word;
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.7;
  font-size: 14px;
  width: 100%;
  max-width: 100%;
  overflow-x: hidden;
  transition: border-color 0.15s;
}
.image-card:hover { border-color: var(--border-base); }
.image-card pre, .image-card code {
  white-space: pre-wrap;
  word-break: break-all;
  max-width: 100%;
  font-size: 13px;
  background: rgba(255,255,255,0.04);
  border-radius: 3px;
  padding: 0 4px;
}

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  width: 100%;
}

/* Copy button */
.copy-btn {
  flex-shrink: 0;
  white-space: nowrap;
  color: var(--text-secondary) !important;
  border: 1px solid var(--border-base) !important;
  border-radius: 6px !important;
  padding: 2px 10px !important;
  font-size: 12px !important;
  height: 28px !important;
  min-height: 28px !important;
  transition: background 0.12s, color 0.12s, border-color 0.12s !important;
}
.copy-btn:hover {
  background: var(--accent-subtle) !important;
  color: var(--accent) !important;
  border-color: var(--accent) !important;
}
.copy-btn .q-btn__content { gap: 3px; }

/* Log textarea */
.log-textarea {
  width: 100%;
  font-family: "JetBrains Mono", "Cascadia Code", monospace;
  font-size: 13px;
  line-height: 1.6;
}
.log-textarea .q-field__control { background: #0a0e1e !important; border: 1px solid var(--border-light) !important; border-radius: var(--radius-sm) !important; }
.log-textarea .q-field__native { color: var(--text-secondary) !important; }

/* Config dialog */
.config-dialog {
  width: min(640px, 92vw);
  max-height: 86vh;
  overflow-y: auto;
  overflow-x: hidden;
  background: var(--bg-surface) !important;
  border: 1px solid var(--border-base);
  border-radius: var(--radius-lg);
  box-shadow: 0 20px 60px rgba(0,0,0,0.5);
}

/* Quasar overrides */
.q-field__control, .q-textarea .q-field__control {
  background: #0a0e1e !important;
  border-radius: var(--radius-sm) !important;
}
.q-field__native, .q-field__label, .q-checkbox__label, .q-radio__label {
  color: var(--text-primary) !important;
}
.q-field__label { font-size: 13px !important; }
.q-checkbox, .q-radio { margin: 0; }
.q-checkbox__svg, .q-radio__svg { color: var(--accent); }
.q-btn--outline { border-color: var(--border-base) !important; color: var(--text-secondary) !important; }
.q-btn--outline:hover { border-color: var(--accent) !important; color: var(--accent) !important; }
.q-btn--standard .q-btn__content { gap: 4px; }
.q-btn--standard:not(.accent-btn) { color: var(--text-secondary); }
.q-card { box-shadow: none !important; background: transparent !important; }
.q-badge { font-weight: 600; letter-spacing: 0; }
.q-tabs__content { gap: 2px; }

/* Accent button */
.accent-btn {
  background: var(--accent) !important;
  color: #fff !important;
  font-weight: 700 !important;
  border-radius: var(--radius-sm) !important;
  transition: background 0.12s, transform 0.1s !important;
  min-height: 36px !important;
  padding: 0 20px !important;
}
.accent-btn:hover { background: var(--accent-hover) !important; }
.accent-btn:active { transform: scale(0.97); }
.accent-btn[disabled] { opacity: 0.4; pointer-events: none; }

/* Status badge */
.status-badge { font-size: 12px; padding: 3px 12px; border-radius: 20px; font-weight: 600; }

/* Links */
a { color: var(--accent); transition: color 0.12s; }
.text-secondary { color: var(--text-secondary); }
.bg-accent-subtle { background: var(--accent-subtle); }
a:hover { color: var(--accent-hover); }

/* Spinner */
.q-spinner { color: var(--accent) !important; }

/* NiceGUI dialog backdrop */
.q-dialog__backdrop { background: rgba(0,0,0,0.55) !important; }

/* Responsive adjustments */
@media (max-width: 640px) {
  .page-wrap { padding: 10px 12px; }
  .result-box { min-height: 180px; font-size: 13px; }
  .toolbar-bar { flex-direction: column; align-items: stretch; }
}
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
    account = options["account"]
    items = fetch_account_news(account)
    items = deduplicate(items)
    bundle = generate_article_bundle(items, account)
    image_prompts = generate_image_prompts(bundle["final"], account) if options["make_images"] else ""
    out_dir, combined = save_outputs(account, bundle, image_prompts)
    feishu_result = None
    if options["send_feishu"]:
        accts = getattr(config, "ACCOUNTS", {})
        feishu_title = accts.get(account, {}).get("feishu_title", f"{account}头条草稿")
        feishu_result = send_feishu(combined, feishu_title)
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
    status_badge.props('color="cyan-5" text-color="black"')
    log_area.value = ""

    for box in [draft_md, final_md, compare_draft_md, compare_final_md,
                revision_md, checklist_md, sources_md]:
        box.content = ""

    image_sections_container.clear()

    options = {
        "account": account.value,
        "make_images": bool(make_images.value),
        "send_feishu": bool(send_to_feishu.value),
    }
    log(f"开始生成：{account.value}")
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
        state["output_dir"] = str(result["out_dir"])

        ip = result["image_prompts"]
        log(f"配图原始内容: {repr(ip[:100]) if ip else '空字符串'}")
        ip = ip or "未生成封面与配图建议。"
        sections = parse_image_sections(ip)
        image_sections_container.clear()
        for sec in sections:
            with image_sections_container:
                note = extract_image_note(sec["content"])
                card = ui.card().classes("w-full image-card gap-2")
                with card:
                    ui.markdown(sec["content"]).classes("w-full")
                    if note:
                        with ui.element("div").classes("w-full bg-accent-subtle q-px-sm q-py-xs"):
                            ui.label("📝 " + note).classes("text-sm")
                    with ui.row().classes("w-full items-center justify-between"):
                        ui.label(sec["title"]).classes("text-sm font-bold")
                        make_copy_button(None, "复制这段", text=sec["content"])

        log(f"抓取并去重后 {result['items_count']} 条")
        log(f"已保存到：{result['out_dir']}")
        if result["feishu_result"] is True:
            log("飞书推送成功")
        elif result["feishu_result"] is False:
            log("飞书未推送成功，已保存本地")
        status_badge.text = "完成"
        status_badge.props('color="green-5" text-color="black"')
        ui.notify("生成完成", type="positive")
    except Exception as exc:
        status_badge.text = "失败"
        status_badge.props('color="red-5" text-color="white"')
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
                ui.label("密钥、模型、事实审校和作者风格").classes("text-sm text-secondary")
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
            ui.button("保存配置", on_click=lambda: (save_config(True), config_dialog.close())).classes("accent-btn")


with ui.column().classes("page-wrap gap-4"):
    with ui.column().classes("sticky top-0 z-10 gap-3"):
        with ui.row().classes("w-full items-center justify-between"):
            with ui.column().classes("gap-0"):
                ui.label("TouTiaoAuto").classes("text-3xl font-extrabold tracking-wide")
                ui.label("事实核验 · 时效过滤 · 分版输出").classes("text-sm text-secondary")
            with ui.row().classes("items-center gap-3"):
                status_badge = ui.badge("就绪", color="grey-7")
                spinner = ui.spinner("dots", size="lg", color="cyan")
                spinner.visible = False

        with ui.row().classes("toolbar-bar w-full items-center justify-between p-3 gap-4"):
            with ui.row().classes("items-center gap-5"):
                account = ui.select(
                    ["科技商业", "影评综艺", "心理科普"],
                    value="科技商业",
                    label="账号",
                ).classes("w-40")
                make_images = ui.checkbox("封面与配图建议", value=True)
                send_to_feishu = ui.checkbox("推送飞书", value=bool(cfg.get("FEISHU_WEBHOOK", "")))
            with ui.row().classes("items-center gap-2"):
                ui.button("配置", icon="settings", on_click=config_dialog.open).props("outline")
                ui.button("输出文件夹", icon="folder_open", on_click=open_output_dir).props("outline")
                run_button = ui.button("开始生成", icon="play_arrow", on_click=start_generation).classes("accent-btn")

    with ui.card().classes("tab-card w-full"):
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
                    with ui.column().classes("gap-2 w-full min-w-0"):
                        compare_draft_md = ui.markdown("").classes("result-box w-full")
                        with ui.row().classes("w-full items-center justify-between pt-2"):
                            ui.label("初稿").classes("font-bold text-lg")
                            ui.badge("AI 初始写作").classes("bg-purple-5 text-white")
                            make_copy_button(compare_draft_md, "复制初稿")
                    with ui.column().classes("gap-2 w-full min-w-0"):
                        compare_final_md = ui.markdown("").classes("result-box w-full")
                        with ui.row().classes("w-full items-center justify-between pt-2"):
                            ui.label("审校修订终版").classes("font-bold text-lg")
                            ui.badge("事实审校后").classes("bg-cyan-5 text-black")
                            make_copy_button(compare_final_md, "复制终版")
            with ui.tab_panel(tab_draft):
                with ui.column().classes("w-full gap-2"):
                    draft_md = ui.markdown("").classes("result-box w-full")
                    with ui.row().classes("w-full items-center justify-between"):
                        ui.label("AI 初稿").classes("font-bold text-lg")
                        make_copy_button(draft_md, "复制初稿")
            with ui.tab_panel(tab_final):
                with ui.column().classes("w-full gap-2"):
                    final_md = ui.markdown("").classes("result-box w-full")
                    with ui.row().classes("w-full items-center justify-between"):
                        ui.label("审校修订终版").classes("font-bold text-lg")
                        make_copy_button(final_md, "复制终版")
            with ui.tab_panel(tab_revision):
                with ui.column().classes("w-full gap-2"):
                    revision_md = ui.markdown("").classes("result-box w-full")
                    with ui.row().classes("w-full items-center justify-between"):
                        ui.label("审查与修订意见").classes("font-bold text-lg")
                        make_copy_button(revision_md, "复制审查意见")
            with ui.tab_panel(tab_check):
                with ui.column().classes("w-full gap-2"):
                    checklist_md = ui.markdown("").classes("result-box w-full")
                    with ui.row().classes("w-full items-center justify-between"):
                        ui.label("发布前自检清单").classes("font-bold text-lg")
                        make_copy_button(checklist_md, "复制自检清单")
            with ui.tab_panel(tab_sources):
                with ui.column().classes("w-full gap-2"):
                    sources_md = ui.markdown("").classes("result-box w-full")
                    with ui.row().classes("w-full items-center justify-between"):
                        ui.label("来源核验").classes("font-bold text-lg")
                        make_copy_button(sources_md, "复制来源")
            with ui.tab_panel(tab_images):
                with ui.column().classes("w-full gap-3"):
                    image_sections_container = ui.column().classes("w-full gap-3")
            with ui.tab_panel(tab_log):
                with ui.column().classes("w-full gap-2"):
                    log_area = ui.textarea(value="").classes("w-full log-textarea").props("readonly rows=27")
                    with ui.row().classes("w-full items-center justify-between"):
                        ui.label("运行日志").classes("font-bold text-lg")
                        make_copy_button(log_area, "复制全部日志")


if __name__ in {"__main__", "__mp_main__"}:
    ui.run(title="TouTiaoAuto", host="127.0.0.1", port=8088, reload=False)

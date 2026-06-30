import asyncio
import html
import json
import os
import re
from datetime import datetime
from pathlib import Path

from dotenv import dotenv_values
from nicegui import ui

import config
from deduper import deduplicate
from fetcher import fetch_account_news, fetch_all_news, search_by_keyword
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
    publish_text = markdown_to_publish_text(bundle.get("final", ""))
    publish_html = markdown_to_publish_html(bundle.get("final", ""))
    files = {
        "01_初稿.md": bundle["draft"],
        "02_审校修订终版.md": bundle["final"],
        "02_发布版_纯文本.txt": publish_text,
        "02_发布版_富文本.html": publish_html,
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


def _compact_markdown(text: str) -> str:
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def markdown_to_publish_text(text: str) -> str:
    text = _compact_markdown(text or "")
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"`(.+?)`", r"\1", text)
    text = re.sub(r"^\s*[-*]\s+", "• ", text, flags=re.MULTILINE)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _inline_markdown_to_html(text: str) -> str:
    escaped = html.escape(text or "")
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"`(.+?)`", r"<code>\1</code>", escaped)
    return escaped


def markdown_to_publish_html(text: str) -> str:
    lines = _compact_markdown(text or "").splitlines()
    parts = ['<article style="font-family:-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;line-height:1.78;color:#111;">']
    paragraph = []

    def flush_paragraph():
        nonlocal paragraph
        if paragraph:
            body = "<br>".join(_inline_markdown_to_html(line.strip()) for line in paragraph if line.strip())
            if body:
                parts.append(f'<p style="margin:0 0 14px;">{body}</p>')
            paragraph = []

    for raw in lines:
        line = raw.strip()
        if not line:
            flush_paragraph()
            continue
        heading = re.match(r"^(#{1,6})\s+(.+)$", line)
        if heading:
            flush_paragraph()
            level = 1 if len(heading.group(1)) == 1 else 2
            size = "24px" if level == 1 else "18px"
            margin = "0 0 16px" if level == 1 else "22px 0 10px"
            parts.append(f'<h{level} style="font-size:{size};line-height:1.35;margin:{margin};font-weight:800;">{_inline_markdown_to_html(heading.group(2))}</h{level}>')
            continue
        bullet = re.match(r"^[-*]\s+(.+)$", line)
        if bullet:
            flush_paragraph()
            parts.append(f'<p style="margin:0 0 10px;">• {_inline_markdown_to_html(bullet.group(1))}</p>')
            continue
        paragraph.append(line)
    flush_paragraph()
    parts.append("</article>")
    return "\n".join(parts)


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


def extract_english_prompt(content: str) -> str | None:
    labels = [
        "完整提示词",
        "完整提示词（英文）",
        "完整提示词(英文)",
        "英文提示词",
        "Prompt",
        "Final Prompt",
        "Image Prompt",
    ]
    for label in labels:
        pattern = rf'(?:\*\*)?{re.escape(label)}(?:\*\*)?\s*[：:]\s*(.+?)(?:\n\s*\n|\n(?:\*\*)?[\u4e00-\u9fffA-Za-z ]+(?:\*\*)?\s*[：:]|\n---|\Z)'
        m = re.search(pattern, content, re.DOTALL | re.IGNORECASE)
        if m:
            prompt = m.group(1).strip().strip("`").strip()
            prompt = prompt.replace("（", "").replace("）", "").replace("(", "").replace(")", "")
            return re.sub(r"\n+", " ", prompt).strip()
    english_lines = [
        line.strip()
        for line in content.splitlines()
        if len(line.strip()) > 80 and len(re.findall(r"[A-Za-z]", line)) > len(line) * 0.45
    ]
    if english_lines:
        return " ".join(english_lines).strip()
    return None


def extract_image_field(content: str, label: str) -> str | None:
    pattern = rf'(?:\*\*)?{re.escape(label)}(?:\*\*)?\s*[：:]\s*(.+?)(?:\n\s*\n|\n(?:\*\*)?[\u4e00-\u9fffA-Za-z ]+(?:\*\*)?\s*[：:]|\n---|\Z)'
    m = re.search(pattern, content, re.DOTALL)
    if not m:
        return None
    return re.sub(r"\s+", " ", m.group(1)).strip()


def extract_image_note(content: str) -> str | None:
    for label in ["图片说明", "配图说明", "说明", "图注"]:
        note = extract_image_field(content, label)
        if note:
            return note
    return None


def extract_locator_anchor(text: str) -> str | None:
    m = re.search(r"定位原文[：:]\s*「(.+?)」", text or "")
    if m:
        return m.group(1).strip()
    m = re.search(r"「(.+?)」", text or "")
    return m.group(1).strip() if m else None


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


def _copy_strip(text):
    return re.sub(r'\n{2,}', '\n', text).strip()


def make_copy_button(source, label="复制", text=None, rich=False):
    def do_copy():
        t = text() if callable(text) else (text if text is not None else (source.content if hasattr(source, 'content') else source.value))
        if t:
            if rich:
                plain = markdown_to_publish_text(t)
                html_text = markdown_to_publish_html(t)
                js = f"""
                (async () => {{
                  const html = {json.dumps(html_text, ensure_ascii=False)};
                  const plain = {json.dumps(plain, ensure_ascii=False)};
                  try {{
                    await navigator.clipboard.write([
                      new ClipboardItem({{
                        'text/html': new Blob([html], {{type: 'text/html'}}),
                        'text/plain': new Blob([plain], {{type: 'text/plain'}})
                      }})
                    ]);
                  }} catch (e) {{
                    await navigator.clipboard.writeText(plain);
                  }}
                }})();
                """
                ui.run_javascript(js)
            else:
                ui.clipboard.write(_copy_strip(t))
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
  color-scheme: dark;
  --bg-base: #0a0f20;
  --bg-page:
    radial-gradient(circle at 10% -10%, rgba(124, 92, 252, 0.20), transparent 28rem),
    radial-gradient(circle at 90% 4%, rgba(34, 211, 238, 0.14), transparent 26rem),
    linear-gradient(135deg, #070b19 0%, #10182d 52%, #07111d 100%);
  --bg-surface: rgba(18, 25, 48, 0.62);
  --bg-raised: rgba(28, 38, 70, 0.76);
  --bg-strong: rgba(8, 13, 27, 0.78);
  --border-base: rgba(226, 232, 255, 0.14);
  --border-light: rgba(226, 232, 255, 0.09);
  --text-primary: #edf3ff;
  --text-secondary: #a8b3d5;
  --text-muted: #687397;
  --accent: #8b5cf6;
  --accent-hover: #a78bfa;
  --accent-subtle: rgba(139, 92, 246, 0.16);
  --accent-gradient: linear-gradient(135deg, #9d62ff 0%, #22d3ee 100%);
  --green: #34d399;
  --red: #fb7185;
  --cyan: #22d3ee;
  --shadow-soft: 0 18px 60px rgba(0, 0, 0, 0.34);
  --inner-glow: inset 0 1px 0 rgba(255, 255, 255, 0.08), inset 0 0 26px rgba(124, 92, 252, 0.08);
  --radius-sm: 6px;
  --radius-md: 8px;
  --radius-lg: 8px;
}
.light {
  color-scheme: light;
  --bg-base: #eef3fb;
  --bg-page:
    radial-gradient(circle at 12% -10%, rgba(139, 92, 246, 0.16), transparent 28rem),
    radial-gradient(circle at 92% 0%, rgba(14, 165, 233, 0.13), transparent 26rem),
    linear-gradient(135deg, #f7faff 0%, #edf4fb 52%, #f7fbff 100%);
  --bg-surface: rgba(255, 255, 255, 0.70);
  --bg-raised: rgba(255, 255, 255, 0.86);
  --bg-strong: rgba(255, 255, 255, 0.80);
  --border-base: rgba(80, 93, 123, 0.18);
  --border-light: rgba(80, 93, 123, 0.12);
  --text-primary: #111827;
  --text-secondary: #475569;
  --text-muted: #718096;
  --accent-subtle: rgba(139, 92, 246, 0.12);
  --shadow-soft: 0 18px 54px rgba(59, 76, 119, 0.16);
  --inner-glow: inset 0 1px 0 rgba(255, 255, 255, 0.92), inset 0 0 26px rgba(14, 165, 233, 0.08);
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
body::before {
  content: "";
  position: fixed;
  inset: 0;
  z-index: -1;
  background: var(--bg-page);
}
.page-wrap { width: 100%; max-width: 1440px; padding: 16px 24px 28px; margin: 0 auto; }
.workspace-panel {
  position: sticky;
  top: 0;
  z-index: 80;
  width: 100%;
  padding: 14px;
  background: var(--bg-surface);
  border: 1px solid var(--border-base);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-soft), var(--inner-glow);
  backdrop-filter: blur(24px) saturate(1.25);
}
.app-header {
  padding: 0;
  background: transparent;
  border: 0;
  border-radius: 0;
  box-shadow: none;
  backdrop-filter: none;
}
.workspace-body {
  display: grid;
  gap: 12px;
}
.account-line,
.action-line {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 12px;
}
.account-line {
  flex-wrap: wrap;
}
.action-line {
  justify-content: flex-start;
  flex-wrap: wrap;
  padding-top: 2px;
}
.action-buttons {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.app-kicker {
  width: fit-content;
  padding: 3px 10px;
  border: 1px solid var(--border-base);
  border-radius: 999px;
  background: var(--accent-subtle);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 700;
}

/* Toolbar */
.toolbar-bar {
  position: relative;
  z-index: 30;
  background: transparent;
  border: 0;
  border-radius: 0;
  box-shadow: none;
  backdrop-filter: none;
}
.toolbar-bar .q-radio__label,
.toolbar-bar .q-checkbox__label { color: var(--text-primary) !important; font-size: 14px; }

/* Tab card */
.tab-card {
  position: relative;
  z-index: 1;
  background: var(--bg-surface);
  border: 1px solid var(--border-base);
  border-radius: var(--radius-md);
  overflow: hidden;
  box-shadow: var(--shadow-soft), var(--inner-glow);
  backdrop-filter: blur(22px) saturate(1.2);
}

/* Tabs */
.q-tab {
  color: var(--text-secondary) !important;
  text-transform: none;
  font-weight: 500;
  letter-spacing: 0;
  min-height: 40px;
  padding: 6px 14px;
  transition: color 0.18s ease, background 0.18s ease, transform 0.18s ease;
  border-radius: var(--radius-sm) var(--radius-sm) 0 0;
}
.q-tab:hover { color: var(--text-primary) !important; background: var(--accent-subtle); transform: translateY(-1px); }
.q-tab--active { color: var(--text-primary) !important; background: var(--accent-subtle); }
.q-tab--active .q-tab__indicator {
  background: var(--accent-gradient);
  height: 2px;
}

/* Tab panels */
.q-tab-panel { padding: 18px; animation: panel-in 190ms ease both; }
@keyframes panel-in {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: translateY(0); }
}

/* Result markdown boxes */
.result-box {
  width: 100%;
  position: relative;
  min-height: 300px;
  max-height: 60vh;
  overflow-y: auto;
  overflow-x: hidden;
  background: var(--bg-strong);
  border: 1px solid var(--border-light);
  border-radius: var(--radius-sm);
  padding: 16px 18px;
  word-wrap: break-word;
  overflow-wrap: break-word;
  word-break: break-word;
  line-height: 1.6;
  font-size: 14px;
  box-shadow: var(--inner-glow);
  backdrop-filter: blur(18px);
  transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
}
.result-box:hover,
.result-box:focus-within {
  border-color: color-mix(in srgb, var(--accent) 54%, transparent);
  box-shadow: var(--inner-glow), 0 14px 34px rgba(0, 0, 0, 0.20);
  transform: translateY(-1px);
}
.result-box.is-empty {
  display: grid;
  place-items: center;
  color: transparent;
}
.result-box.is-empty::before {
  content: "";
  width: min(230px, 70%);
  aspect-ratio: 1.65;
  display: block;
  background:
    url("data:image/svg+xml,%3Csvg width='260' height='158' viewBox='0 0 260 158' fill='none' xmlns='http://www.w3.org/2000/svg'%3E%3Crect x='34' y='30' width='192' height='104' rx='18' fill='url(%23a)' stroke='rgba(255,255,255,.42)'/%3E%3Cpath d='M72 61h68M72 82h112M72 103h88' stroke='rgba(255,255,255,.72)' stroke-width='8' stroke-linecap='round'/%3E%3Ccircle cx='202' cy='55' r='18' fill='%2322d3ee' fill-opacity='.9'/%3E%3Cpath d='M195 56l5 5 10-13' stroke='white' stroke-width='4' stroke-linecap='round' stroke-linejoin='round'/%3E%3Cellipse cx='130' cy='146' rx='90' ry='10' fill='rgba(34,211,238,.18)'/%3E%3Cdefs%3E%3ClinearGradient id='a' x1='34' y1='30' x2='226' y2='134' gradientUnits='userSpaceOnUse'%3E%3Cstop stop-color='%238b5cf6' stop-opacity='.42'/%3E%3Cstop offset='1' stop-color='%2322d3ee' stop-opacity='.22'/%3E%3C/linearGradient%3E%3C/defs%3E%3C/svg%3E") center / contain no-repeat;
  filter: drop-shadow(0 24px 34px rgba(34, 211, 238, 0.10));
}
.result-box.is-empty::after {
  content: "等待生成内容";
  color: var(--text-secondary);
  position: absolute;
  left: 0;
  right: 0;
  bottom: 34px;
  text-align: center;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0;
}
.result-box.is-loading {
  color: transparent;
  background:
    linear-gradient(90deg, transparent, rgba(255,255,255,0.10), transparent) -40% 0 / 42% 100% no-repeat,
    linear-gradient(var(--bg-strong), var(--bg-strong)) padding-box;
  animation: shimmer 1.15s infinite linear;
}
.result-box.is-loading::before {
  content: "";
  position: absolute;
  inset: 18px;
  border-radius: var(--radius-sm);
  background:
    linear-gradient(90deg, rgba(255,255,255,.10) 0 26%, transparent 26% 100%) 0 0/100% 22px,
    linear-gradient(90deg, rgba(255,255,255,.08) 0 72%, transparent 72% 100%) 0 48px/100% 18px,
    linear-gradient(90deg, rgba(255,255,255,.08) 0 84%, transparent 84% 100%) 0 84px/100% 18px,
    linear-gradient(90deg, rgba(255,255,255,.08) 0 58%, transparent 58% 100%) 0 120px/100% 18px;
  background-repeat: no-repeat;
}
@keyframes shimmer {
  to { background-position: 140% 0, 0 0; }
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
.result-box p { margin: 0; }
.result-box h1, .result-box h2, .result-box h3, .result-box h4 {
  margin: 0.2em 0;
  font-weight: 700;
  color: #fff;
}
.result-box h1 { font-size: 1.35em; border-bottom: 1px solid var(--border-light); padding-bottom: 0.2em; }
.result-box h2 { font-size: 1.15em; }
.result-box h3 { font-size: 1.05em; color: var(--cyan); }
.result-box ul, .result-box ol { padding-left: 1.5em; margin: 0; }
.result-box li { margin: 0; }
.result-box strong { color: #fff; font-weight: 600; }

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
  background: var(--bg-strong);
  border: 1px solid var(--border-light);
  border-radius: var(--radius-sm);
  padding: 16px 18px;
  word-wrap: break-word;
  overflow-wrap: break-word;
  word-break: break-word;
  line-height: 1.6;
  font-size: 14px;
  width: 100%;
  max-width: 100%;
  overflow-x: hidden;
  box-shadow: var(--inner-glow);
  backdrop-filter: blur(18px);
  transition: border-color 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
}
.image-card:hover { border-color: var(--accent); transform: scale(1.01); box-shadow: var(--inner-glow), 0 16px 34px rgba(0, 0, 0, 0.20); }
.image-card p { margin: 0; }
.image-card h1, .image-card h2, .image-card h3 { margin: 0.2em 0; font-weight: 700; color: #fff; }
.image-card pre, .image-card code {
  white-space: pre-wrap;
  word-break: break-word;
  max-width: 100%;
  font-size: 13px;
  background: rgba(255,255,255,0.04);
  border-radius: 3px;
  padding: 0 4px;
}
.image-prompt-box {
  width: 100%;
  max-height: none;
  overflow: visible;
}
.image-prompt-box pre {
  width: 100%;
  max-height: 260px;
  overflow-y: auto;
  overflow-x: hidden;
  white-space: pre-wrap !important;
  word-break: break-word !important;
  padding: 12px 14px !important;
  line-height: 1.55;
  background: rgba(255,255,255,0.055) !important;
  border: 1px solid var(--border-light);
  border-radius: var(--radius-sm);
}
.image-prompt-box code {
  white-space: pre-wrap !important;
  word-break: break-word !important;
  padding: 0 !important;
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
.log-textarea .q-field__control { background: var(--bg-strong) !important; border: 1px solid var(--border-light) !important; border-radius: var(--radius-sm) !important; backdrop-filter: blur(18px); }
.log-textarea .q-field__native { color: var(--text-secondary) !important; }

/* Config dialog */
.config-dialog {
  width: min(720px, 94vw);
  max-height: 88vh;
  overflow-y: auto;
  overflow-x: hidden;
  background: var(--bg-surface) !important;
  border: 1px solid var(--border-base);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-soft);
  backdrop-filter: blur(24px) saturate(1.2);
}
.config-section {
  border: 1px solid var(--border-light);
  border-radius: var(--radius-sm);
  padding: 12px 14px;
}
.config-section-label {
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  color: var(--text-muted);
  margin-bottom: 6px;
}

/* Config inputs darker bg for contrast */
.config-input .q-field__control { background: var(--bg-strong) !important; }
.config-input .q-field__native { color: var(--text-primary) !important; font-size: 13px !important; }
.config-input .q-field__label { color: var(--text-secondary) !important; font-size: 12px !important; }

/* Quasar overrides */
.q-field__control, .q-textarea .q-field__control {
  background: var(--bg-strong) !important;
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
.q-card { box-shadow: none !important; background: transparent; }
.q-badge { font-weight: 600; letter-spacing: 0; }
.gradient-badge {
  background: var(--accent-gradient) !important;
  color: white !important;
  border: 1px solid rgba(255,255,255,0.18);
  box-shadow: 0 8px 22px rgba(34, 211, 238, 0.12);
}
.q-tabs__content { gap: 2px; }

/* Accent button */
.accent-btn {
  background: var(--accent-gradient) !important;
  color: #fff !important;
  font-weight: 700 !important;
  border-radius: var(--radius-sm) !important;
  box-shadow: 0 12px 28px rgba(34, 211, 238, 0.16);
  transition: filter 0.12s ease, transform 0.1s ease, box-shadow 0.18s ease !important;
  min-height: 38px !important;
  padding: 0 22px !important;
}
.accent-btn:hover { filter: brightness(1.08); box-shadow: 0 16px 34px rgba(139, 92, 246, 0.22); }
.accent-btn:active { transform: scale(0.97); }
.accent-btn[disabled] { opacity: 0.4; pointer-events: none; }

/* Status badge */
.status-badge { font-size: 12px; padding: 3px 12px; border-radius: 20px; font-weight: 600; }

/* Utility */
.text-muted { color: var(--text-muted); }
.text-2xs { font-size: 10px; line-height: 1.3; }

/* Hidden select for state binding */
.hidden-select { display: none; }

/* Account selector buttons */
.account-btn-group { display: flex; flex-wrap: wrap; gap: 8px; }
.account-btn {
  cursor: pointer;
  border: 1px solid var(--border-base);
  border-radius: var(--radius-md);
  padding: 7px 15px;
  background: rgba(255,255,255,0.035);
  transition: transform 0.16s ease, background 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  min-width: 102px;
  user-select: none;
  min-height: 74px;
  position: relative;
  overflow: hidden;
}
.account-btn:hover {
  background: rgba(255,255,255,0.04);
  border-color: var(--accent);
  transform: scale(1.015);
  box-shadow: var(--inner-glow);
}
.account-btn.active {
  background:
    linear-gradient(var(--bg-surface), var(--bg-surface)) padding-box,
    var(--accent-gradient) border-box;
  border-color: transparent;
  box-shadow: var(--inner-glow), 0 10px 24px rgba(34, 211, 238, 0.12);
}
.account-btn.active::after {
  content: "";
  position: absolute;
  inset: auto 14px 7px;
  height: 2px;
  border-radius: 999px;
  background: var(--accent-gradient);
}
.account-btn.active .account-btn-label { color: #fff; }
.account-btn .account-btn-label { font-weight: 600; font-size: 14px; color: var(--text-secondary); transition: color 0.15s; white-space: nowrap; }
.account-btn:hover .account-btn-label { color: var(--text-primary); }
.account-btn .account-btn-icon { font-size: 21px; line-height: 1; }
.account-btn .account-btn-tagline { font-size: 10px; color: var(--text-muted); line-height: 1.2; white-space: nowrap; }
.topic-composer {
  position: relative;
  z-index: 40;
  flex: 999 1 520px;
  min-width: min(520px, 100%);
  display: grid;
  grid-template-columns: minmax(18rem, 1fr) 144px 156px;
  gap: 8px;
  align-items: stretch;
  padding: 8px;
  border: 1px solid var(--border-light);
  border-radius: var(--radius-md);
  background: linear-gradient(135deg, rgba(255,255,255,0.07), rgba(255,255,255,0.025));
  box-shadow: var(--inner-glow);
  backdrop-filter: blur(18px) saturate(1.15);
  animation: panel-in 180ms ease both;
}
.toolbar-bar:has(.topic-composer) {
  margin-bottom: 0;
}
.topic-input {
  width: 100%;
  min-width: 0;
}
.topic-style-select {
  width: 144px;
}
.topic-mode-select {
  width: 156px;
}
.topic-input .q-field__control,
.topic-style-select .q-field__control,
.topic-mode-select .q-field__control {
  min-height: 58px !important;
  border: 1px solid transparent !important;
  background:
    linear-gradient(var(--bg-strong), var(--bg-strong)) padding-box,
    linear-gradient(135deg, rgba(255,255,255,0.12), rgba(255,255,255,0.03)) border-box !important;
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.06);
  transition: border-color 0.16s ease, box-shadow 0.16s ease, background 0.16s ease;
}
.topic-input .q-field__control:hover,
.topic-style-select .q-field__control:hover,
.topic-mode-select .q-field__control:hover {
  box-shadow: var(--inner-glow);
}
.topic-input.q-field--focused .q-field__control,
.topic-style-select.q-field--focused .q-field__control,
.topic-mode-select.q-field--focused .q-field__control {
  background:
    linear-gradient(var(--bg-strong), var(--bg-strong)) padding-box,
    var(--accent-gradient) border-box !important;
  box-shadow: var(--inner-glow), 0 10px 26px rgba(34, 211, 238, 0.12);
}
.topic-input .q-field__native,
.topic-style-select .q-field__native,
.topic-mode-select .q-field__native {
  font-weight: 600;
}
.topic-style-select .q-field__label,
.topic-mode-select .q-field__label {
  color: var(--text-secondary) !important;
  font-weight: 700;
}
.topic-style-select .q-field__append,
.topic-mode-select .q-field__append {
  color: var(--text-secondary) !important;
}
.topic-input textarea {
  resize: vertical;
  min-height: 34px !important;
}
.topic-select-popup {
  z-index: 9000 !important;
  overflow: hidden;
  border: 1px solid color-mix(in srgb, var(--accent) 46%, var(--border-base));
  border-radius: var(--radius-md);
  background: rgba(11, 17, 34, 0.96) !important;
  color: var(--text-primary) !important;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.46), var(--inner-glow);
  backdrop-filter: blur(22px) saturate(1.2);
}
.q-menu,
.q-menu .q-virtual-scroll__content {
  border-radius: var(--radius-md) !important;
}
.q-menu {
  z-index: 9000 !important;
  overflow: hidden !important;
  border: 1px solid color-mix(in srgb, var(--accent) 42%, var(--border-base)) !important;
  background: rgba(11, 17, 34, 0.96) !important;
  color: var(--text-primary) !important;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.46), var(--inner-glow) !important;
  backdrop-filter: blur(22px) saturate(1.2);
}
.q-menu .q-list,
.q-menu .q-virtual-scroll__content {
  background: transparent !important;
  color: var(--text-primary) !important;
}
.q-menu .q-item {
  min-height: 42px !important;
  padding: 9px 14px !important;
  color: var(--text-secondary) !important;
  background: transparent !important;
  border-bottom: 1px solid rgba(255,255,255,0.045);
}
.q-menu .q-item:last-child {
  border-bottom: 0;
}
.q-menu .q-item__label,
.q-menu .q-item__section {
  color: inherit !important;
  font-weight: 650;
}
.q-menu .q-item--active,
.q-menu .q-item.q-manual-focusable--focused,
.q-menu .q-item:hover {
  background: linear-gradient(135deg, rgba(139, 92, 246, 0.22), rgba(34, 211, 238, 0.14)) !important;
  color: #fff !important;
}
.topic-select-popup .q-item {
  min-height: 42px;
  padding: 9px 14px;
  color: var(--text-secondary) !important;
  border-bottom: 1px solid rgba(255,255,255,0.045);
}
.topic-select-popup .q-item:last-child {
  border-bottom: 0;
}
.topic-select-popup .q-item__label,
.topic-select-popup .q-item__section {
  color: inherit !important;
  font-weight: 650;
}
.topic-select-popup .q-item--active,
.topic-select-popup .q-item.q-manual-focusable--focused,
.topic-select-popup .q-item:hover {
  background: linear-gradient(135deg, rgba(139, 92, 246, 0.22), rgba(34, 211, 238, 0.14)) !important;
  color: #fff !important;
}
.light .topic-select-popup {
  background: rgba(255, 255, 255, 0.96) !important;
  color: var(--text-primary) !important;
  box-shadow: 0 24px 60px rgba(59, 76, 119, 0.20);
}
.light .q-menu {
  background: rgba(255, 255, 255, 0.96) !important;
  color: var(--text-primary) !important;
  box-shadow: 0 24px 60px rgba(59, 76, 119, 0.20) !important;
}
.light .q-menu .q-list,
.light .q-menu .q-virtual-scroll__content {
  background: transparent !important;
}
.light .q-menu .q-item {
  color: var(--text-secondary) !important;
  border-bottom-color: rgba(15,23,42,0.07);
}
.light .q-menu .q-item--active,
.light .q-menu .q-item.q-manual-focusable--focused,
.light .q-menu .q-item:hover {
  background: linear-gradient(135deg, rgba(139, 92, 246, 0.14), rgba(14, 165, 233, 0.12)) !important;
  color: var(--text-primary) !important;
}
.light .topic-select-popup .q-item {
  color: var(--text-secondary) !important;
  border-bottom-color: rgba(15,23,42,0.07);
}
.light .topic-select-popup .q-item--active,
.light .topic-select-popup .q-item.q-manual-focusable--focused,
.light .topic-select-popup .q-item:hover {
  background: linear-gradient(135deg, rgba(139, 92, 246, 0.14), rgba(14, 165, 233, 0.12)) !important;
  color: var(--text-primary) !important;
}
.option-strip {
  width: auto;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.glass-check {
  min-height: 38px;
  padding: 6px 10px;
  border: 1px solid var(--border-light);
  border-radius: var(--radius-sm);
  background: rgba(255,255,255,0.035);
  transition: background 0.16s ease, border-color 0.16s ease, transform 0.16s ease;
}
.glass-check:hover {
  background: var(--accent-subtle);
  border-color: var(--accent);
  transform: translateY(-1px);
}

/* Account group divider */
.account-btn-divider {
  width: 1px;
  background: var(--border-light);
  align-self: stretch;
  margin: 4px 2px;
  flex-shrink: 0;
}

/* Links */
a { color: var(--accent); transition: color 0.12s; }
.text-secondary { color: var(--text-secondary); }
.bg-accent-subtle { background: var(--accent-subtle); }
a:hover { color: var(--accent-hover); }

/* Spinner */
.q-spinner { color: var(--accent) !important; }
.glass-icon-btn {
  border: 1px solid var(--border-base) !important;
  background: rgba(255,255,255,0.05) !important;
  color: var(--text-secondary) !important;
}

/* NiceGUI dialog backdrop — solid dark to prevent page bleed */
.q-dialog__backdrop { background: rgba(0,0,0,0.78) !important; backdrop-filter: blur(2px) !important; }

/* Ensure dialog card itself is fully opaque */
.config-dialog { background: var(--bg-surface) !important; }
.config-dialog .q-card__section { background: transparent; }

/* Responsive adjustments */
@media (max-width: 640px) {
  .page-wrap { padding: 10px 12px; }
  .workspace-panel { padding: 12px; }
  .app-header { align-items: stretch; gap: 10px; }
  .workspace-body { gap: 10px; }
  .action-line { align-items: stretch; }
  .action-buttons { width: 100%; }
  .action-buttons .q-btn { flex: 1 1 0; min-width: 0; }
  .result-box { min-height: 220px; font-size: 13px; }
  .toolbar-bar { flex-direction: column; align-items: stretch; }
  .account-btn-group { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); width: 100%; }
  .account-btn { min-width: 0; padding: 9px 10px; }
  .account-btn-divider { display: none; }
  .topic-composer { grid-template-columns: 1fr; min-width: 100%; }
  .topic-style-select,
  .topic-mode-select { width: 100%; }
  .q-tab { padding-inline: 10px; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation-duration: 1ms !important; transition-duration: 1ms !important; }
}
</style>
<script>
window.toutiaoUi = {
  refreshResultStates() {
    document.querySelectorAll('.result-box').forEach((box) => {
      const text = (box.textContent || '').trim();
      box.classList.toggle('is-empty', !text && !box.classList.contains('is-loading'));
    });
  },
  setLoading(value) {
    document.querySelectorAll('.result-box').forEach((box) => {
      box.classList.toggle('is-loading', Boolean(value));
      box.classList.toggle('is-empty', !value && !(box.textContent || '').trim());
    });
  },
  toggleTheme() {
    document.documentElement.classList.toggle('light');
    localStorage.setItem('toutiao-theme', document.documentElement.classList.contains('light') ? 'light' : 'dark');
  }
};
document.addEventListener('DOMContentLoaded', () => {
  if (localStorage.getItem('toutiao-theme') === 'light') {
    document.documentElement.classList.add('light');
  }
  const observer = new MutationObserver(() => window.toutiaoUi.refreshResultStates());
  document.querySelectorAll('.result-box').forEach((box) => observer.observe(box, { childList: true, subtree: true, characterData: true }));
  window.toutiaoUi.refreshResultStates();
});
</script>
""")


def log(message):
    log_area.value = (log_area.value + "\n" if log_area.value else "") + split_log_line(message)


def set_result_loading(is_loading: bool):
    ui.run_javascript(f"window.toutiaoUi && window.toutiaoUi.setLoading({str(is_loading).lower()});")


def refresh_result_states():
    ui.run_javascript("window.toutiaoUi && window.toutiaoUi.refreshResultStates();")


_ACCOUNT_COLORS = {
    "科技": "#7c5cfc",
    "商业": "#7c5cfc",
    "影评": "#f59e0b",
    "综艺": "#f59e0b",
    "心理科普": "#10b981",
    "主题写作": "#f97316",
}
_ACCOUNT_HOVERS = {
    "科技": "#9371ff",
    "商业": "#9371ff",
    "影评": "#fbbf24",
    "综艺": "#fbbf24",
    "心理科普": "#34d399",
    "主题写作": "#fb923c",
}
_ACCOUNT_ICONS = {
    "科技": "rocket_launch",
    "商业": "business_center",
    "影评": "movie",
    "综艺": "live_tv",
    "心理科普": "psychology",
    "主题写作": "edit",
}


def switch_account(name):
    account.value = name
    accent = _ACCOUNT_COLORS[name]
    hover = _ACCOUNT_HOVERS[name]
    icon = _ACCOUNT_ICONS[name]
    js = (
        'document.querySelectorAll(".account-btn").forEach(function(b){b.classList.remove("active")});'
        + 'document.querySelectorAll(".account-btn").forEach(function(b){if(b.textContent.includes("'
        + icon
        + '"))b.classList.add("active")});'
        + 'document.documentElement.style.setProperty("--accent","'
        + accent
        + '");'
        + 'document.documentElement.style.setProperty("--accent-hover","'
        + hover
        + '");'
    )
    ui.run_javascript(js)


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


def _sort_recent(items):
    return sorted(items, key=lambda x: x.get("published_at", ""), reverse=True)


def _unique_by_url_or_title(items):
    seen = set()
    unique = []
    for item in items:
        uid = item.get("url") or item.get("title", "")
        if uid and uid not in seen:
            seen.add(uid)
            unique.append(item)
    return unique


def _topic_terms(topic: str):
    return [term.strip().lower() for term in re.split(r"[,\s，、/\\;；]+", topic or "") if term.strip()]


def _item_text(item):
    return " ".join([
        str(item.get("title", "")),
        str(item.get("summary", "")),
        str(item.get("source", "")),
    ]).lower()


def _filter_topic_core_matches(topic: str, items):
    terms = _topic_terms(topic)
    if len(terms) <= 1:
        return items
    primary = terms[0]
    required_terms = [primary] + [term for term in terms[1:] if re.search(r"[a-zA-Z0-9]", term)]
    strict = [item for item in items if all(term in _item_text(item) for term in required_terms)]
    if strict:
        return strict
    primary_matches = [item for item in items if primary in _item_text(item)]
    return primary_matches


async def start_generation():
    if state["running"]:
        return
    if not save_config(notify=False):
        return

    is_topic = account.value == "主题写作"
    if is_topic:
        topic = topic_input.value.strip()
        if not topic:
            ui.notify("请输入写作主题", type="warning")
            return

    state["running"] = True
    run_button.disable()
    spinner.visible = True
    set_result_loading(True)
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
    if is_topic:
        persona = topic_persona.value
        options["persona"] = persona
        options["topic"] = topic
        options["writing_mode"] = topic_mode.value
        log(f"写作主题：{topic}（{persona} / {topic_mode.value}）")
    try:
        if is_topic:
            result = await asyncio.to_thread(topic_generation_job, options)
        else:
            result = await asyncio.to_thread(generation_job, options)
        bundle = result["bundle"]
        draft_md.content = _compact_markdown(bundle["draft"])
        final_md.content = _compact_markdown(bundle["final"])
        compare_draft_md.content = _compact_markdown(bundle["draft"])
        compare_final_md.content = _compact_markdown(bundle["final"])
        revision_md.content = _compact_markdown(bundle.get("revision_notes", ""))
        checklist_md.content = _compact_markdown(bundle["checklist"])
        sources_md.content = _compact_markdown(bundle.get("sources", ""))
        state["output_dir"] = str(result["out_dir"])

        ip = result["image_prompts"]
        log(f"配图原始内容: {repr(ip[:100]) if ip else '空字符串'}")
        ip = ip or "未生成封面与配图建议。"
        sections = parse_image_sections(ip)
        image_sections_container.clear()
        for sec in sections:
            with image_sections_container:
                note = extract_image_note(sec["content"])
                en = extract_english_prompt(sec["content"])
                card = ui.card().classes("w-full image-card gap-2")
                with card:
                    ui.label(sec["title"]).classes("font-bold text-lg")
                    for label in ["类型", "插入位置", "服务内容", "画面核心", "视觉风格", "主体", "构图", "色彩方案", "光线氛围", "信息流适配"]:
                        value = extract_image_field(sec["content"], label)
                        if value:
                            with ui.row().classes("w-full items-start gap-2"):
                                ui.label(label).classes("text-sm font-bold text-secondary").style("min-width: 72px")
                                ui.label(value).classes("text-sm").style("flex: 1")
                                if label == "插入位置":
                                    anchor = extract_locator_anchor(value)
                                    if anchor:
                                        make_copy_button(None, "复制锚点", text=anchor)
                    if note:
                        with ui.row().classes("w-full items-start gap-2 image-note-row"):
                            ui.label("图片说明").classes("text-sm font-bold text-secondary").style("min-width: 72px")
                            ui.label(note).classes("text-sm").style("flex: 1")
                    if en:
                        ui.label("英文提示词").classes("text-sm font-bold text-secondary")
                        ui.markdown(f"```text\n{en}\n```").classes("w-full image-prompt-box")
                    else:
                        ui.label("原始配图内容").classes("text-sm font-bold text-secondary")
                        ui.markdown(f"```text\n{sec['content']}\n```").classes("w-full image-prompt-box")
                    with ui.row().classes("w-full items-center justify-between"):
                        ui.label("配图操作").classes("text-sm font-bold")
                        if en:
                            make_copy_button(None, "复制提示词 (EN)", text=en)
                        else:
                            make_copy_button(None, "复制这段", text=sec["content"])

        log(f"抓取并去重后 {result['items_count']} 条")
        if result.get("material_note"):
            log(result["material_note"])
        log(f"已保存到：{result['out_dir']}")
        if result["feishu_result"] is True:
            log("飞书推送成功")
        elif result["feishu_result"] is False:
            log("飞书未推送成功，已保存本地")
        status_badge.text = "完成"
        status_badge.props('color="green-5" text-color="black"')
        refresh_result_states()
        ui.notify("生成完成", type="positive")
    except Exception as exc:
        status_badge.text = "失败"
        status_badge.props('color="red-5" text-color="white"')
        log(f"错误：{exc}")
        ui.notify(str(exc), type="negative")
    finally:
        spinner.visible = False
        set_result_loading(False)
        run_button.enable()
        state["running"] = False


def topic_generation_job(options):
    persona = options["persona"]
    topic = options["topic"]
    writing_mode = options.get("writing_mode", "深度分析")
    items = fetch_all_news() if persona in ("泛热点", "热点") else fetch_account_news(persona)
    items = deduplicate(items)
    raw_matched = search_by_keyword(topic, items, limit=30, min_score=1.2)
    matched = _filter_topic_core_matches(topic, raw_matched)
    raw_matched_count = len(raw_matched)
    matched_count = len(matched)

    if matched_count >= 6:
        context_items = _unique_by_url_or_title(matched[:24])
        material_note = f"主题素材较充足：核心命中 {matched_count} 条，已使用前 {len(context_items)} 条相关素材。"
    elif matched_count > 0:
        context_items = _unique_by_url_or_title(matched)
        material_note = f"主题素材偏少：核心命中 {matched_count} 条，未混入无关近期素材；生成后建议重点核对事实。"
    else:
        context_items = []
        if raw_matched_count > 0:
            material_note = f"找到 {raw_matched_count} 条边缘相关素材，但未命中主题核心词，已避免偏题使用；建议换更具体关键词或等待更多来源。"
        else:
            material_note = "未找到直接匹配素材，已避免混入无关资讯；建议补充更具体关键词或人工核对事实。"

    bundle = generate_article_bundle(context_items, persona, topic=topic, writing_mode=writing_mode)
    image_prompts = generate_image_prompts(bundle["final"], persona) if options["make_images"] else ""
    out_dir, combined = save_outputs(f"topic_{persona}", bundle, image_prompts)
    feishu_result = None
    if options["send_feishu"]:
        accts = getattr(config, "ACCOUNTS", {})
        feishu_title = f"📝 {topic[:20]}" if topic else accts.get(persona, {}).get("feishu_title", f"{persona}头条草稿")
        feishu_result = send_feishu(combined, feishu_title)
    return {
        "items_count": f"{matched_count} 条核心匹配 / {raw_matched_count} 条相关召回 / {len(context_items)} 条上下文",
        "material_note": material_note,
        "bundle": bundle,
        "image_prompts": image_prompts,
        "out_dir": out_dir,
        "feishu_result": feishu_result,
    }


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

        with ui.element("div").classes("config-section w-full"):
            ui.label("API 连接").classes("config-section-label")
            api_key = ui.input("API Key", value=cfg.get("API_KEY", ""), password=True, password_toggle_button=True).classes("w-full config-input")
            webhook = ui.input("飞书 Webhook", value=cfg.get("FEISHU_WEBHOOK", ""), password=True, password_toggle_button=True).classes("w-full config-input")
            base_url = ui.input("Base URL", value=cfg.get("BASE_URL", "https://agent.uumit.com/v1")).classes("w-full config-input")
            model = ui.input("模型", value=cfg.get("MODEL", "deepseek-v4-pro")).classes("w-full config-input")

        with ui.element("div").classes("config-section w-full"):
            ui.label("内容策略").classes("config-section-label")
            with ui.row().classes("w-full items-center gap-4"):
                max_age = ui.input("新闻窗口（小时）", value=cfg.get("CURRENT_NEWS_MAX_AGE_HOURS", "36")).classes("w-32 config-input")
                require_time = ui.checkbox("要求有发布时间", value=cfg.get("REQUIRE_PUBLISHED_TIME", "true").lower() == "true")
                review_pass = ui.checkbox("启用二次审校", value=cfg.get("ENABLE_REVIEW_PASS", "true").lower() == "true")

        with ui.element("div").classes("config-section w-full"):
            ui.label("作者风格").classes("config-section-label")
            author_style = ui.textarea("全局作者风格覆盖（留空使用各账号默认人设）", value=cfg.get("AUTHOR_STYLE", "")).classes("w-full config-input").props("rows=5")

        with ui.row().classes("w-full justify-end gap-2 pt-1"):
            ui.button("取消", on_click=config_dialog.close).props("outline")
            ui.button("保存配置", on_click=lambda: (save_config(True), config_dialog.close())).classes("accent-btn")


with ui.column().classes("page-wrap gap-4"):
    with ui.column().classes("workspace-panel gap-3"):
        with ui.row().classes("app-header w-full items-center justify-between"):
            with ui.column().classes("gap-0"):
                ui.label("本地内容工作台").classes("app-kicker")
                ui.label("AutoLayout").classes("text-3xl font-extrabold tracking-wide")
                ui.label("事实核验 · 时效过滤 · 分版输出").classes("text-sm text-secondary")
            with ui.row().classes("items-center gap-3"):
                status_badge = ui.badge("就绪", color="grey-7").classes("status-badge")
                spinner = ui.spinner("dots", size="lg", color="cyan")
                spinner.visible = False
                ui.button(icon="contrast", on_click=lambda: ui.run_javascript("window.toutiaoUi && window.toutiaoUi.toggleTheme();")).props("round flat").classes("glass-icon-btn")

        with ui.element("div").classes("workspace-body"):
            with ui.row().classes("account-line min-w-0"):
                with ui.row().classes("toolbar-bar w-full items-center gap-3 min-w-0"):
                    account = ui.select(
                        ["科技", "商业", "影评", "综艺", "心理科普", "主题写作"],
                        value="科技",
                    ).classes("hidden-select")
                    with ui.element("div").classes("account-btn-group"):
                        for i, (name, icon, tagline) in enumerate([
                            ("科技", "rocket_launch", "SaaS · 前沿科技"),
                            ("商业", "business_center", "财经 · 行业分析"),
                        ]):
                            with ui.element("div").classes(f"account-btn{' active' if i == 0 else ''}").on("click", lambda n=name: switch_account(n)):
                                ui.icon(icon).classes("account-btn-icon")
                                ui.label(name).classes("account-btn-label")
                                ui.label(tagline).classes("account-btn-tagline")
                        ui.element("div").classes("account-btn-divider")
                        for name, icon, tagline in [
                            ("影评", "movie", "电影 · 影视评论"),
                            ("综艺", "live_tv", "综艺 · 娱乐节目"),
                        ]:
                            with ui.element("div").classes("account-btn").on("click", lambda n=name: switch_account(n)):
                                ui.icon(icon).classes("account-btn-icon")
                                ui.label(name).classes("account-btn-label")
                                ui.label(tagline).classes("account-btn-tagline")
                        ui.element("div").classes("account-btn-divider")
                        with ui.element("div").classes("account-btn").on("click", lambda: switch_account("心理科普")):
                            ui.icon("psychology").classes("account-btn-icon")
                            ui.label("心理科普").classes("account-btn-label")
                            ui.label("心理学 · 认知 · 社会").classes("account-btn-tagline")
                        ui.element("div").classes("account-btn-divider")
                        with ui.element("div").classes("account-btn").on("click", lambda: switch_account("主题写作")):
                            ui.icon("edit").classes("account-btn-icon")
                            ui.label("主题写作").classes("account-btn-label")
                            ui.label("输入主题 · AI 写稿").classes("account-btn-tagline")
                    with ui.element("div").classes("topic-composer").bind_visibility_from(account, 'value', value='主题写作'):
                        topic_input = ui.textarea("写作主题", placeholder="输入一个明确主题，例如：DeepSeek 最新动态、2025 AI 趋势").classes("topic-input").props("rows=2 input-class=text-sm autogrow")
                        topic_persona = ui.select(
                            ["泛热点", "娱乐热点", "科技", "商业", "影评", "综艺", "心理科普"],
                            value="泛热点",
                            label="写作风格",
                        ).classes("topic-style-select").props("popup-content-class=topic-select-popup options-dense")
                        topic_mode = ui.select(
                            ["深度分析", "热点快评", "科普解释", "争议拆解", "清单攻略"],
                            value="深度分析",
                            label="写作模式",
                        ).classes("topic-mode-select").props("popup-content-class=topic-select-popup options-dense")

            with ui.row().classes("action-line"):
                with ui.element("div").classes("option-strip"):
                    make_images = ui.checkbox("封面与配图", value=True).classes("glass-check")
                    send_to_feishu = ui.checkbox("推送飞书", value=bool(cfg.get("FEISHU_WEBHOOK", ""))).classes("glass-check")
                with ui.row().classes("action-buttons"):
                    ui.button("配置", icon="settings", on_click=config_dialog.open).props("outline")
                    ui.button("输出文件夹", icon="folder_open", on_click=open_output_dir).props("outline")
                    run_button = ui.button("开始生成", icon="play_arrow", on_click=start_generation).classes("accent-btn")

    with ui.card().classes("tab-card w-full"):
        with ui.tabs().classes("w-full") as tabs:
            tab_compare = ui.tab("初稿 vs 终版").props('icon="compare_arrows"')
            tab_draft = ui.tab("初稿").props('icon="edit_note"')
            tab_final = ui.tab("审校终版").props('icon="fact_check"')
            tab_revision = ui.tab("审查意见").props('icon="rate_review"')
            tab_check = ui.tab("自检清单").props('icon="checklist"')
            tab_sources = ui.tab("来源核验").props('icon="source"')
            tab_images = ui.tab("配图").props('icon="image"')
            tab_log = ui.tab("运行日志").props('icon="terminal"')
        with ui.tab_panels(tabs, value=tab_compare).classes("w-full bg-transparent"):
            with ui.tab_panel(tab_compare):
                with ui.element("div").classes("compare-grid w-full"):
                    with ui.column().classes("gap-2 w-full min-w-0"):
                        compare_draft_md = ui.markdown("").classes("result-box w-full")
                        with ui.row().classes("w-full items-center justify-between pt-2"):
                            ui.label("初稿").classes("font-bold text-lg")
                            ui.badge("AI 初始写作").classes("gradient-badge")
                            make_copy_button(compare_draft_md, "复制初稿")
                    with ui.column().classes("gap-2 w-full min-w-0"):
                        compare_final_md = ui.markdown("").classes("result-box w-full")
                        with ui.row().classes("w-full items-center justify-between pt-2"):
                            ui.label("审校修订终版").classes("font-bold text-lg")
                            ui.badge("事实审校后").classes("gradient-badge")
                            make_copy_button(compare_final_md, "复制富文本", rich=True)
                            make_copy_button(compare_final_md, "复制纯文本", text=lambda: markdown_to_publish_text(compare_final_md.content))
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
                        make_copy_button(final_md, "复制富文本", rich=True)
                        make_copy_button(final_md, "复制纯文本", text=lambda: markdown_to_publish_text(final_md.content))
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
    ui.run(title="AutoLayout", host="127.0.0.1", port=8088, reload=False)

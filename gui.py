import os
import queue
import threading
from datetime import datetime
from pathlib import Path
from tkinter import BooleanVar, StringVar, Tk, Text, END, BOTH, LEFT, RIGHT, X, Y
from tkinter import filedialog, messagebox, ttk

from dotenv import dotenv_values

import config
from deduper import deduplicate
from fetcher import fetch_biz_news, fetch_tech_news
from image_prompt import generate_image_prompts
from notifier import send_feishu
from processor import generate_article_bundle

ROOT = Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env"
OUTPUT_DIR = ROOT / "output" / "gui"


def read_env():
    return dotenv_values(ENV_PATH)


def write_env(updates):
    existing_lines = []
    if ENV_PATH.exists():
        existing_lines = ENV_PATH.read_text(encoding="utf-8-sig").splitlines()

    seen = set()
    new_lines = []
    for line in existing_lines:
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in updates:
            new_lines.append(f"{key}={updates[key]}")
            seen.add(key)
        else:
            new_lines.append(line)

    for key, value in updates.items():
        if key not in seen:
            new_lines.append(f"{key}={value}")

    ENV_PATH.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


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

    for name, content in files.items():
        (out_dir / name).write_text(content or "", encoding="utf-8")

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
    (out_dir / "00_完整结果.md").write_text(combined, encoding="utf-8")
    return out_dir, combined


class TouTiaoAutoGUI:
    def __init__(self):
        self.root = Tk()
        self.root.title("TouTiaoAuto 可视化创作助手")
        self.root.geometry("1180x780")
        self.root.minsize(980, 660)

        self.events = queue.Queue()
        self.running = False
        self.last_output_dir = None
        self.run_options = {}

        cfg = read_env()
        self.api_key = StringVar(value=cfg.get("API_KEY", ""))
        self.base_url = StringVar(value=cfg.get("BASE_URL", "https://agent.uumit.com/v1"))
        self.model = StringVar(value=cfg.get("MODEL", "deepseek-v4-pro"))
        self.webhook = StringVar(value=cfg.get("FEISHU_WEBHOOK", ""))
        self.max_age = StringVar(value=cfg.get("CURRENT_NEWS_MAX_AGE_HOURS", "36"))
        self.require_time = BooleanVar(value=(cfg.get("REQUIRE_PUBLISHED_TIME", "true").lower() == "true"))
        self.review_pass = BooleanVar(value=(cfg.get("ENABLE_REVIEW_PASS", "true").lower() == "true"))
        self.send_to_feishu = BooleanVar(value=bool(cfg.get("FEISHU_WEBHOOK", "")))
        self.make_images = BooleanVar(value=True)
        self.topic = StringVar(value="科技")

        self._build_style()
        self._build_layout(cfg.get("AUTHOR_STYLE", ""))
        self.root.after(150, self._drain_events)

    def _build_style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#10131f")
        style.configure("Panel.TFrame", background="#171b2b", relief="flat")
        style.configure("TLabel", background="#10131f", foreground="#e8ecff")
        style.configure("Panel.TLabel", background="#171b2b", foreground="#e8ecff")
        style.configure("TButton", padding=8)
        style.configure("Accent.TButton", padding=10)
        style.configure("TCheckbutton", background="#171b2b", foreground="#e8ecff")
        style.configure("TRadiobutton", background="#171b2b", foreground="#e8ecff")
        style.configure("TNotebook", background="#10131f")
        style.configure("TNotebook.Tab", padding=(12, 7))

    def _build_layout(self, author_style):
        root = ttk.Frame(self.root, padding=14)
        root.pack(fill=BOTH, expand=True)

        header = ttk.Frame(root)
        header.pack(fill=X, pady=(0, 12))
        ttk.Label(header, text="TouTiaoAuto", font=("Microsoft YaHei UI", 20, "bold")).pack(side=LEFT)
        ttk.Label(header, text="事实核验 · 时效过滤 · 分版输出", font=("Microsoft YaHei UI", 10)).pack(side=LEFT, padx=12)

        body = ttk.Frame(root)
        body.pack(fill=BOTH, expand=True)

        left = ttk.Frame(body, style="Panel.TFrame", padding=12)
        left.pack(side=LEFT, fill=Y, padx=(0, 12))

        right = ttk.Frame(body)
        right.pack(side=RIGHT, fill=BOTH, expand=True)

        self._build_config_panel(left, author_style)
        self._build_output_panel(right)

    def _entry(self, parent, label, var, show=None):
        ttk.Label(parent, text=label, style="Panel.TLabel").pack(anchor="w", pady=(8, 2))
        entry = ttk.Entry(parent, textvariable=var, width=42, show=show)
        entry.pack(fill=X)
        return entry

    def _build_config_panel(self, parent, author_style):
        ttk.Label(parent, text="基础配置", style="Panel.TLabel", font=("Microsoft YaHei UI", 13, "bold")).pack(anchor="w")
        self._entry(parent, "API Key", self.api_key, show="*")
        self._entry(parent, "Base URL", self.base_url)
        self._entry(parent, "模型", self.model)
        self._entry(parent, "飞书 Webhook", self.webhook, show="*")
        self._entry(parent, "今日新闻窗口（小时）", self.max_age)

        ttk.Checkbutton(parent, text="要求新闻必须有发布时间", variable=self.require_time).pack(anchor="w", pady=(10, 0))
        ttk.Checkbutton(parent, text="启用二次事实审校", variable=self.review_pass).pack(anchor="w")
        ttk.Checkbutton(parent, text="生成封面与配图建议", variable=self.make_images).pack(anchor="w")
        ttk.Checkbutton(parent, text="完成后推送飞书", variable=self.send_to_feishu).pack(anchor="w")

        ttk.Label(parent, text="作者风格", style="Panel.TLabel", font=("Microsoft YaHei UI", 12, "bold")).pack(anchor="w", pady=(14, 4))
        self.author_style = Text(parent, width=42, height=8, wrap="word", bg="#0d1020", fg="#e8ecff", insertbackground="#e8ecff")
        self.author_style.insert("1.0", author_style)
        self.author_style.pack(fill=X)

        topic_box = ttk.LabelFrame(parent, text="运行版块")
        topic_box.pack(fill=X, pady=14)
        ttk.Radiobutton(topic_box, text="早间科技版块", variable=self.topic, value="科技").pack(anchor="w", padx=8, pady=4)
        ttk.Radiobutton(topic_box, text="傍晚商业版块", variable=self.topic, value="商业").pack(anchor="w", padx=8, pady=4)

        ttk.Button(parent, text="保存配置", command=self.save_config).pack(fill=X, pady=(4, 8))
        self.run_button = ttk.Button(parent, text="开始生成", style="Accent.TButton", command=self.start_generation)
        self.run_button.pack(fill=X)
        ttk.Button(parent, text="打开输出文件夹", command=self.open_output_dir).pack(fill=X, pady=(8, 0))

    def _build_output_panel(self, parent):
        self.status = StringVar(value="就绪")
        ttk.Label(parent, textvariable=self.status).pack(anchor="w", pady=(0, 8))

        self.progress = ttk.Progressbar(parent, mode="indeterminate")
        self.progress.pack(fill=X, pady=(0, 10))

        self.tabs = ttk.Notebook(parent)
        self.tabs.pack(fill=BOTH, expand=True)
        self.texts = {}
        for name in ["初稿", "审校修订终版", "初稿 vs 终版", "审查与修订意见", "发布前自检清单", "封面与配图建议", "运行日志"]:
            if name == "初稿 vs 终版":
                frame = ttk.Frame(self.tabs)
                pane = ttk.PanedWindow(frame, orient="horizontal")
                pane.pack(fill=BOTH, expand=True)

                left_frame = ttk.Frame(pane)
                right_frame = ttk.Frame(pane)
                ttk.Label(left_frame, text="初稿").pack(anchor="w", padx=8, pady=(6, 2))
                ttk.Label(right_frame, text="审校修订终版").pack(anchor="w", padx=8, pady=(6, 2))

                draft_text = Text(left_frame, wrap="word", bg="#0d1020", fg="#e8ecff", insertbackground="#e8ecff", padx=10, pady=10)
                final_text = Text(right_frame, wrap="word", bg="#0d1020", fg="#e8ecff", insertbackground="#e8ecff", padx=10, pady=10)
                draft_text.pack(fill=BOTH, expand=True)
                final_text.pack(fill=BOTH, expand=True)
                pane.add(left_frame, weight=1)
                pane.add(right_frame, weight=1)

                self.tabs.add(frame, text=name)
                self.texts["对照_初稿"] = draft_text
                self.texts["对照_终版"] = final_text
                continue

            frame = ttk.Frame(self.tabs)
            text = Text(frame, wrap="word", bg="#0d1020", fg="#e8ecff", insertbackground="#e8ecff", padx=10, pady=10)
            text.pack(fill=BOTH, expand=True)
            self.tabs.add(frame, text=name)
            self.texts[name] = text

    def save_config(self, notify=True):
        try:
            int(self.max_age.get().strip())
        except ValueError:
            messagebox.showerror("配置错误", "今日新闻窗口必须是数字。")
            return

        write_env({
            "API_KEY": self.api_key.get().strip(),
            "BASE_URL": self.base_url.get().strip(),
            "MODEL": self.model.get().strip(),
            "FEISHU_WEBHOOK": self.webhook.get().strip(),
            "CURRENT_NEWS_MAX_AGE_HOURS": self.max_age.get().strip(),
            "REQUIRE_PUBLISHED_TIME": str(self.require_time.get()).lower(),
            "ENABLE_REVIEW_PASS": str(self.review_pass.get()).lower(),
            "AUTHOR_STYLE": self.author_style.get("1.0", END).strip().replace("\n", " "),
        })
        config.reload_settings()
        self.log("配置已保存。")
        if notify:
            messagebox.showinfo("完成", "配置已保存到 .env。")

    def start_generation(self):
        if self.running:
            return
        self.save_config(notify=False)
        self.run_options = {
            "topic": self.topic.get(),
            "make_images": self.make_images.get(),
            "send_to_feishu": self.send_to_feishu.get(),
        }
        self.running = True
        self.run_button.configure(state="disabled")
        self.progress.start(10)
        self.status.set("正在生成，请稍候...")
        for text in self.texts.values():
            text.delete("1.0", END)
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        try:
            topic = self.run_options.get("topic", "科技")
            self.events.put(("log", f"开始抓取{topic}新闻..."))
            items = fetch_tech_news() if topic == "科技" else fetch_biz_news()
            items = deduplicate(items)
            self.events.put(("log", f"抓取并去重后 {len(items)} 条。"))

            bundle = generate_article_bundle(items, topic)
            self.events.put(("tab", "初稿", bundle["draft"]))
            self.events.put(("tab", "审校修订终版", bundle["final"]))
            self.events.put(("tab", "对照_初稿", bundle["draft"]))
            self.events.put(("tab", "对照_终版", bundle["final"]))
            self.events.put(("tab", "审查与修订意见", bundle.get("revision_notes", "")))
            self.events.put(("tab", "发布前自检清单", bundle["checklist"]))

            image_prompts = ""
            if self.run_options.get("make_images", True):
                self.events.put(("log", "正在生成封面与配图建议..."))
                image_prompts = generate_image_prompts(bundle["final"])
                self.events.put(("tab", "封面与配图建议", image_prompts))

            out_dir, combined = save_outputs(topic, bundle, image_prompts)
            self.events.put(("output_dir", str(out_dir)))
            self.events.put(("log", f"已保存到：{out_dir}"))

            if self.run_options.get("send_to_feishu", False):
                self.events.put(("log", "正在推送飞书..."))
                ok = send_feishu(combined, f"{topic}头条草稿")
                self.events.put(("log", "飞书推送成功。" if ok else "飞书未推送成功，已保存本地。"))

            self.events.put(("done", "生成完成"))
        except Exception as exc:
            self.events.put(("error", str(exc)))

    def _drain_events(self):
        while True:
            try:
                kind, *payload = self.events.get_nowait()
            except queue.Empty:
                break

            if kind == "log":
                self.log(payload[0])
            elif kind == "tab":
                name, content = payload
                self.set_text(name, content)
            elif kind == "output_dir":
                self.last_output_dir = payload[0]
            elif kind == "done":
                self.status.set(payload[0])
                self.progress.stop()
                self.run_button.configure(state="normal")
                self.running = False
                self.log(payload[0])
            elif kind == "error":
                self.status.set("生成失败")
                self.progress.stop()
                self.run_button.configure(state="normal")
                self.running = False
                self.log("错误：" + payload[0])
                messagebox.showerror("生成失败", payload[0])

        self.root.after(150, self._drain_events)

    def set_text(self, tab, content):
        text = self.texts[tab]
        text.delete("1.0", END)
        text.insert("1.0", content or "")

    def log(self, message):
        now = datetime.now().strftime("%H:%M:%S")
        text = self.texts["运行日志"]
        text.insert(END, f"[{now}] {message}\n")
        text.see(END)

    def open_output_dir(self):
        target = self.last_output_dir or str(OUTPUT_DIR)
        Path(target).mkdir(parents=True, exist_ok=True)
        os.startfile(target)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    TouTiaoAutoGUI().run()

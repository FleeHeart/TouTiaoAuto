# TouTiaoAuto

TouTiaoAuto 是一个面向今日头条图文创作的本地辅助工具。支持多账号内容生成，包含：

- 🌅 **科技商业** — 抓取科技/商业 RSS，生成观点型分析文章
- 🎬 **影评综艺** — 抓取影视综艺 RSS，生成推荐/吐槽式短评
- 🧠 **心理科普** — 抓取心理学/认知科学 RSS，生成基于研究的科普长文

> 说明：本项目用于提升内容生产的事实准确性、时效性和人工审校效率，不用于绕过平台审核或规避 AI 检测。最终发布前仍建议作者人工确认事实、观点和合规风险。

## 功能特点

- NiceGUI 可视化界面，浏览器本地访问（http://127.0.0.1:8088）
- 支持配置 API Key、模型、飞书 Webhook 和作者风格
- 支持 3 个账号：**科技商业** / **影评综艺** / **心理科普**，各自独立的人设、写作规范、配图风格和事实审校策略
- 不同账号使用不同的 RSS 源和不同的 LLM System Prompt，互不干扰
- 默认只使用带发布时间且在指定时间窗口内的新闻（科技商业 36h，影评/心理 72h）
- 初稿与审校终版左右对照展示
- 终版正文与审查意见、自检清单分离
- 自动生成封面提示词和文中配图插入建议
- 可推送飞书，也可保存到本地 Markdown 文件

## 项目结构

```text
TouTiaoAuto/
├── nicegui_app.py        # NiceGUI 可视化主程序（唯一入口）
├── processor.py          # 文章生成与二次审校（3 套人设+写作规范）
├── image_prompt.py       # 封面与配图建议生成（3 套视觉风格）
├── fetcher.py            # RSS 新闻抓取（通用化，按账号配置动态抓取）
├── fact_guard.py         # 时效过滤与证据包构建
├── deduper.py            # 去重与排序
├── notifier.py           # 飞书推送与本地保存
├── config.py             # 环境变量配置 + ACCOUNTS 账号定义
├── run.py                # CLI 入口（自动打开浏览器）
├── run.bat               # 一键启动入口（双击运行）
├── setup.bat             # 初始化安装
├── set_key.bat           # API Key 快速配置
├── update_key.py         # API Key 配置工具
├── requirements.txt      # Python 依赖
├── .env.template         # 配置模板
├── scheduler_setup.ps1   # 已废弃，保留参考
└── venv/                 # 虚拟环境
```

## 安装

建议使用 Python 3.10+。

```bat
cd /d D:\项目\TouTiaoAuto
python -m venv venv
call venv\Scripts\activate.bat
pip install -r requirements.txt
copy .env.template .env
```

然后编辑 `.env`，填写自己的配置：

```env
API_KEY=your_api_key_here
BASE_URL=https://agent.uumit.com/v1
MODEL=deepseek-v4-pro
FEISHU_WEBHOOK=
CURRENT_NEWS_MAX_AGE_HOURS=36
REQUIRE_PUBLISHED_TIME=true
ENABLE_REVIEW_PASS=true
AUTHOR_STYLE=身份：理工务实型创作者。语气：理性克制、精简干练。
```

## 启动

运行（双击）：

```bat
run.bat
```

然后打开 http://127.0.0.1:8088

或手动：

```bat
call venv\Scripts\activate.bat
python nicegui_app.py
```

## 使用流程

1. 点击右上角 `配置`，填写 API Key、Base URL、模型、飞书 Webhook 和作者风格。
2. 在顶部下拉框选择账号：`科技商业` / `影评综艺` / `心理科普`。
3. 按需勾选 `封面与配图建议`、`推送飞书`。
4. 点击 `开始生成`。
5. 在结果区查看对应账号的生成结果。

## 输出文件

每次生成都会保存到：

```text
output/nicegui/YYYYMMDD_HHMMSS_版块/
```

文件包括：

```text
00_完整结果.md
01_初稿.md
02_审校修订终版.md
03_审查与修订意见.md
04_发布前自检清单.md
05_来源核验.md
06_封面与配图建议.md
```

其中 `02_审校修订终版.md` 是可以复制到今日头条编辑器的正文版本；审查意见、自检清单、来源核验和配图建议不会混入终版正文。

## 事实与时效控制

项目通过 `fact_guard.py` 做基础事实保护：

- 解析 RSS 发布时间
- 默认过滤超过 `CURRENT_NEWS_MAX_AGE_HOURS` 的旧信息
- 默认要求新闻必须带发布时间
- 为大模型构建包含标题、来源、发布时间、链接和摘要的证据包
- 二次审校会删除或改写证据包无法支持的事实

这可以降低“旧闻当今日”“多家公司事件混写”“金额/估值无来源”等问题，但不能替代人工审校。

## 安全提醒

- `.env`、`.env.0`、日志、输出和虚拟环境已被 `.gitignore` 忽略。
- 不要把真实 API Key、飞书 Webhook 提交到 GitHub。
- 如果密钥曾经被公开发送或截图展示，建议立即轮换。

## 常见问题

### 打开 127.0.0.1:8088 提示连接被拒绝

说明 NiceGUI 服务没有运行。请先双击 `run_nicegui.bat`，看到服务启动后再打开页面。

### 飞书没有收到消息

检查 `.env` 中 `FEISHU_WEBHOOK` 是否为空，或在 GUI 配置弹窗中填写 Webhook。

### 某些 RSS 源抓取失败

个别源超时或返回 405 属于常见情况。程序会记录 warning，并继续使用其他可用源。

## License

未指定许可证。公开仓库如需他人复用，建议补充 MIT / Apache-2.0 等开源许可证。

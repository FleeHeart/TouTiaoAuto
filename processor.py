from openai import OpenAI
from typing import List, Dict
import config
from deduper import sort_by_relevance
from fact_guard import build_evidence_pack, build_source_appendix, filter_current_items
from utils import setup_logger

logger = setup_logger("processor")

SYSTEM_PROMPT = """你是一个资深的科技/商业内容创作者，也是严谨的事实核验编辑。你的写作风格是：
1. 观点鲜明，有自己独立的判断
2. 语言精炼有力，像资深评论员
3. 善于从事件中提炼出「对普通人有什么影响」的视角
4. 适当使用英文专业术语并在括号中给出中文解释，如 AGI（通用人工智能）

你的任务不是做新闻摘要，而是做「观点驱动式创作」。
但你必须遵守事实边界：
- 只能使用用户提供的证据包信息，不得编造公司名、融资金额、估值、日期、人物背景或引用。
- 没有证据支持的内容，只能写成推测或问题，不能写成事实。
- 涉及“今天、最新、同期、完成融资、估值”等时间和交易表述，必须能在证据包中找到对应来源。
- 单一来源的信息要标注“据单一来源”，避免写成全网确认。
- 输出必须保留作者补充观点的位置，让真人作者完成最后判断。"""


def build_messages(items: List[Dict], topic_label: str):
    evidence_pack = build_evidence_pack(items)

    user_prompt = f"""今天是{__import__('datetime').datetime.now().strftime('%Y年%m月%d日')}。

以下是经过时效过滤的{topic_label}领域证据包。请注意：这不是素材库，而是事实边界。

{evidence_pack}

作者个人写作习惯/思考方式：
{config.AUTHOR_STYLE}

请按以下流程创作一篇观点驱动型图文稿件：

## 第一步：选题
从以上信息中，选出一个最值得讨论的话题。要求：
- 有争议性或讨论价值
- 适合普通读者理解
- 你能写出差异化观点

## 第二步：输出稿件

格式要求如下（使用 Markdown）：

# [标题：一句话概括观点，要抓眼球]

摘要：
（60 字以内，用作头条的「文章摘要/导语」。）

📌 事件背景
（2-3句话简述发生了什么。关键事实要写清楚来源和日期，但表达要自然，不要像资料表。）

💡 核心分析（2-4个点，每个点配论据）
**1. [观点标题]**
（用 1-2 个自然段写：事实依据/数据支撑、你的解读、对普通人的影响。）

**2. [观点标题]**
（同上。）

🗣️ [你的看法]
（保留「[你的看法]」标记，留出 3-5 个引导问题，帮助作者补充真实个人观点和经历。）

额外要求：
- 不使用“震惊、炸裂、疯了、全网刷屏”等无证据的夸张词。
- 不要为了顺滑而合并不同公司的融资事件。
- 不要输出无法核验的“据消息人士”“业内人士称”。
- 文章应像作者基于证据写出的评论初稿，而不是自动化模板。
- 文章正文格式要干净，便于直接复制到今日头条：标题、摘要、事件背景、核心分析、你的看法，层级不要混乱。"""
    return user_prompt


def review_and_revise(client: OpenAI, draft: str, items: List[Dict]) -> str:
    evidence_pack = build_evidence_pack(items)
    source_appendix = build_source_appendix(items)
    review_prompt = f"""请作为发布前事实审校编辑，基于证据包审查并修订草稿。

证据包：
{evidence_pack}

草稿：
{draft}

请执行：
1. 删除或改写证据包无法支持的事实、金额、日期、估值、公司背景。
2. 将“今天/最新/同期”等时间表述改成有证据支持的精确日期或“近日”。
3. 保留作者观点空间，不替作者伪造个人经历。
4. 终版正文必须是可直接复制粘贴到今日头条发布的版本；不要包含审查意见、修改说明、自检清单、内部备注、提示词、来源附录。
5. 审查与修订意见只说明你改了哪些风险点，不要混入终版正文。
6. 发布前自检清单列出事实准确性、时效性、来源数量、需要作者亲自确认的点。

请严格按以下三个分隔标签输出，标签不能改名，不能增删：

<<<FINAL_ARTICLE>>>
这里放“可直接发布的终版正文”。只允许出现标题、摘要、事件背景、核心分析、你的看法；不要出现审查意见、自检清单、来源链接列表、配图提示词。
正文格式必须整齐：标题一行，摘要单独一段，正文分段清楚，核心分析用 2-4 个编号小标题。

<<<REVISION_NOTES>>>
这里放审查与修订意见，说明从初稿到终版主要修了什么。

<<<PRE_PUBLISH_CHECKLIST>>>
这里放发布前自检清单。

可用来源附录：
{source_appendix}
"""
    response = client.chat.completions.create(
        model=config.MODEL,
        messages=[
            {"role": "system", "content": "你是严谨的中文事实核验编辑，重视时效、来源和平台合规。"},
            {"role": "user", "content": review_prompt},
        ],
        temperature=0.2,
        max_tokens=5000,
    )
    return response.choices[0].message.content


def _between(text: str, start: str, end: str | None = None) -> str:
    start_idx = text.find(start)
    if start_idx == -1:
        return ""
    start_idx += len(start)
    end_idx = text.find(end, start_idx) if end else -1
    if end and end_idx != -1:
        return text[start_idx:end_idx].strip()
    return text[start_idx:].strip()


def split_review_output(reviewed: str) -> Dict[str, str]:
    final = _between(reviewed, "<<<FINAL_ARTICLE>>>", "<<<REVISION_NOTES>>>")
    notes = _between(reviewed, "<<<REVISION_NOTES>>>", "<<<PRE_PUBLISH_CHECKLIST>>>")
    checklist = _between(reviewed, "<<<PRE_PUBLISH_CHECKLIST>>>")

    if not final:
        legacy_markers = ["发布前自检", "## 发布前自检", "### 发布前自检", "📋 发布前自检"]
        final = reviewed.strip()
        for marker in legacy_markers:
            idx = reviewed.find(marker)
            if idx != -1:
                final = reviewed[:idx].rstrip()
                checklist = reviewed[idx:].strip()
                break

    if not notes:
        notes = "审查与修订意见\n- 未识别到独立审查意见，请人工对照初稿与终版。"
    if not checklist:
        checklist = "发布前自检清单\n- 未识别到独立自检清单，请人工确认关键事实、发布时间、来源链接和平台合规风险。"

    return {"final": final, "revision_notes": notes, "checklist": checklist}


def generate_article_bundle(items: List[Dict], topic_label: str) -> Dict[str, str]:
    if not config.API_KEY:
        raise RuntimeError("未配置 API_KEY，请先在可视化程序中保存 API Key。")
    current_items = sort_by_relevance(filter_current_items(items))
    if not current_items:
        raise RuntimeError("没有抓取到 36 小时内且带发布时间的有效信息，已阻止生成“今日最新”稿件。")

    client = OpenAI(api_key=config.API_KEY, base_url=config.BASE_URL)
    user_msg = build_messages(current_items, topic_label)
    response = client.chat.completions.create(
        model=config.MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.8,
        max_tokens=4000,
    )
    draft = response.choices[0].message.content
    logger.info(f"LLM 初稿生成完成，长度 {len(draft)} 字")

    if config.ENABLE_REVIEW_PASS:
        reviewed = review_and_revise(client, draft, current_items)
        logger.info(f"LLM 审校修订完成，长度 {len(reviewed)} 字")
        split = split_review_output(reviewed)
    else:
        split = {
            "final": draft,
            "revision_notes": "审查与修订意见\n- 二次审校已关闭，未生成审查与修订意见。",
            "checklist": "发布前自检\n- 二次审校已关闭，请人工确认事实、时效、来源和平台合规风险。",
        }

    return {
        "draft": draft,
        "final": split["final"],
        "revision_notes": split["revision_notes"],
        "checklist": split["checklist"],
        "sources": build_source_appendix(current_items),
    }


def generate_draft(items: List[Dict], topic_label: str) -> str:
    if not config.API_KEY:
        return "【错误】未配置 API_KEY，请先运行 set_key.bat 设置。"
    try:
        bundle = generate_article_bundle(items, topic_label)
        return (
            bundle["final"]
            + "\n\n---\n\n# 审查与修订意见\n\n"
            + bundle.get("revision_notes", "")
            + "\n\n---\n\n# 发布前自检清单\n\n"
            + bundle["checklist"]
        )
    except Exception as e:
        logger.error(f"LLM 生成失败: {e}")
        return f"【错误】LLM 生成失败: {e}"

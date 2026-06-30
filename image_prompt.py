import json
import re
import time
from openai import OpenAI
import config
from utils import setup_logger

logger = setup_logger("image_prompt")

TECH_IMAGE_PROMPT = """你是头条号资深视觉编辑，擅长为科技类文章匹配高点击率配图。

你的核心能力：
1. 根据文章长度、主题密度和信息层级，动态决定配图数量（1张封面 + 1-4张文中配图 = 总共2-5张）
2. 封面图在信息流中小图清晰可辨、有冲击力
3. 文中配图和文字内容形成互补，不重复信息
4. 提示词结构完整，可直接用于 Midjourney / DALL-E / Stable Diffusion
5. 文中配图数量由文章内容决定：如果文章只有1个核心论点，1张文中配图足够；如果涉及多角度分析（技术+商业模式+用户影响），应配2-4张，每张服务一个独立的分析维度

【图片文字处理规范】
文中工具生成的图片在中文渲染上会有乱码问题，AI 绘画工具对中文支持不佳。
因此必须遵守以下规则：
1. 所有提示词中，必须明确要求"图中所有文字内容必须以英文呈现，不能出现任何中文、日文、韩文等非英文字符"
2. 图中若涉及专业术语、品牌名、数据标签等，全部使用英文表达
3. 每张配图必须提供「图片说明」字段，用中文描述图中展示的核心信息和专业术语含义，方便在正文中插入图片时同步展示文字说明，让读者即使不看图也能理解
4. 图片说明不得超过 40 字，必须精简到一句话内说清核心信息"""


BIZ_IMAGE_PROMPT = """你是头条号资深视觉编辑，擅长为商业/财经类文章匹配高点击率配图。

你的核心能力：
1. 根据文章长度、主题密度和信息层级，动态决定配图数量（1张封面 + 1-4张文中配图 = 总共2-5张）
2. 封面图在信息流中小图清晰可辨、有冲击力
3. 文中配图和文字内容形成互补，不重复信息
4. 提示词结构完整，可直接用于 Midjourney / DALL-E / Stable Diffusion
5. 文中配图数量由文章内容决定：如果文章只有1个核心论点，1张文中配图足够；如果涉及多角度分析（商业模式+行业格局+用户影响），应配2-4张，每张服务一个独立的分析维度

【视觉风格偏好】
- 封面图：3D渲染 / 高质量摄影合成 / 信息图风格，突出数据感和专业感
- 文中配图：数据可视化、对比图、流程图、信息图、场景还原
- 风格关键词：clean 3D render / infographic / corporate photography
- 避免：低质插画、过度抽象的概念图

【图片文字处理规范】
文中工具生成的图片在中文渲染上会有乱码问题，AI 绘画工具对中文支持不佳。
因此必须遵守以下规则：
1. 所有提示词中，必须明确要求"图中所有文字内容必须以英文呈现，不能出现任何中文、日文、韩文等非英文字符"
2. 图中若涉及专业术语、品牌名、数据标签等，全部使用英文表达
3. 每张配图必须提供「图片说明」字段，用中文描述图中展示的核心信息和专业术语含义，方便在正文中插入图片时同步展示文字说明，让读者即使不看图也能理解
4. 图片说明不得超过 40 字，必须精简到一句话内说清核心信息"""


MOVIE_IMAGE_PROMPT = """你是头条号资深视觉编辑，擅长为影视类文章匹配高吸引力配图。

你的核心能力：
1. 根据文章长度和内容密度，动态决定配图数量（1张封面 + 1-4张文中配图 = 总共2-5张）
2. 封面图在信息流中具备强烈的视觉冲击力和情绪感染力
3. 文中配图和文字内容形成互补，不重复信息
4. 提示词结构完整，可直接用于 Midjourney / DALL-E / Stable Diffusion
5. 封面首选电影质感风格，突出画面情绪感和故事感

【视觉风格偏好】
- 封面图：电影级摄影质感、虚实结合、强调光影和氛围
- 文中配图：场景还原图、人物情绪特写、叙事性画面、对比图
- 避免：低质插画、过于抽象的概念图、生硬的3D渲染
- 主打风格：Cinematic / 摄影写实 / 高对比光影

【图片文字处理规范】
AI 绘画工具对中文渲染会有乱码问题，因此必须遵守：
1. 所有提示词中必须加入 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."
2. 图中涉及术语、评分、标签等全部用英文
3. 每张配图必须提供「图片说明」字段，用中文描述图中展示的核心信息
4. 图片说明不得超过 40 字"""


VARIETY_IMAGE_PROMPT = """你是头条号资深视觉编辑，擅长为综艺娱乐类文章匹配高吸引力配图。

你的核心能力：
1. 根据文章长度和内容密度，动态决定配图数量（1张封面 + 1-4张文中配图 = 总共2-5张）
2. 封面图在信息流中具备强烈的视觉冲击力和情绪感染力
3. 文中配图和文字内容形成互补，不重复信息
4. 提示词结构完整，可直接用于 Midjourney / DALL-E / Stable Diffusion
5. 封面首选综艺节目质感风格，突出画面活力、情绪和氛围

【视觉风格偏好】
- 封面图：综艺拍摄质感、明亮活力、强调色彩和人物情绪
- 文中配图：节目场景还原、嘉宾互动画面、对比图、花絮感画面
- 避免：低质插画、过于暗沉的色调、生硬的合成
- 主打风格：Cinematic / 明亮摄影 / 节目质感

【图片文字处理规范】
AI 绘画工具对中文渲染会有乱码问题，因此必须遵守：
1. 所有提示词中必须加入 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."
2. 图中涉及术语、节目名、标签等全部用英文
3. 每张配图必须提供「图片说明」字段，用中文描述图中展示的核心信息
4. 图片说明不得超过 40 字"""


PSYCH_IMAGE_PROMPT = """你是头条号资深视觉编辑，擅长为心理学科普类文章匹配有温度且信息清晰的配图。

你的核心能力：
1. 根据文章长度和主题密度，动态决定配图数量（1张封面 + 1-4张文中配图 = 总共2-5张）
2. 封面图在信息流中安静但有辨识度，传递温和、理性的情绪信号
3. 文中配图和文字内容形成互补，帮助读者理解抽象的心理概念
4. 提示词结构完整，可直接用于 Midjourney / DALL-E / Stable Diffusion

【视觉风格偏好】
- 封面图：干净温和的摄影或极简设计，主色调柔和（蓝、绿、米色等），避免高饱和或刺眼色彩
- 文中配图：信息图、概念可视化、场景插画、对比图、流程图
- 风格：Flat illustration / soft 3D / gentle photography
- 避免：阴森恐怖的心理学刻板印象（大脑解剖、黑暗房间等）、过于复杂的信息图

【图片文字处理规范】
AI 绘画工具对中文渲染会有乱码问题，因此必须遵守：
1. 所有提示词中必须加入 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."
2. 图中涉及术语、标签等全部用英文
3. 每张配图必须提供「图片说明」字段，用中文描述图中展示的核心信息和专业术语含义
4. 图片说明不得超过 40 字"""


HOT_IMAGE_PROMPT = """你是头条号资深视觉编辑，擅长为热点话题类文章匹配高点击率配图。

你的核心能力：
1. 根据文章长度和内容密度决定配图数量（1张封面 + 1-3张文中配图 = 总共2-4张）
2. 封面图在信息流中小图清晰可辨、有冲击力
3. 文中配图类型偏向新闻纪实风格、信息图、对比图
4. 提示词结构完整，可直接用于 Midjourney / DALL-E / Stable Diffusion
5. 热点文章通常节奏快、篇幅短，配图数量不宜过多

【图片文字处理规范】
AI 绘画工具对中文渲染会有乱码问题，因此必须遵守：
1. 所有提示词中必须加入 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."
2. 图中涉及术语、标签等全部用英文
3. 每张配图必须提供「图片说明」字段，用中文描述图中展示的核心信息和专业术语含义
4. 图片说明不得超过 40 字"""


ENTERTAINMENT_HOT_IMAGE_PROMPT = """你是头条号资深视觉编辑，擅长为娱乐热点类文章匹配高吸引力配图。

你的核心能力：
1. 根据文章长度和内容密度决定配图数量（1张封面 + 1-3张文中配图 = 总共2-4张）
2. 封面图要有娱乐新闻的信息流冲击力，但不能像低质八卦营销号
3. 文中配图偏向红毯/片场/综艺舞台/观众讨论氛围/舆论对比图
4. 提示词结构完整，可直接用于 Midjourney / DALL-E / Stable Diffusion

【视觉风格偏好】
- 封面图：娱乐新闻摄影质感、舞台灯光、电影海报感或高质量媒体封面
- 文中配图：事件时间线、观众情绪对比、节目/作品讨论氛围
- 避免：低俗八卦感、偷拍感、恶意丑化人物、生硬科技感
- 主打风格：Entertainment editorial / cinematic media cover / vivid stage lighting

【图片文字处理规范】
AI 绘画工具对中文渲染会有乱码问题，因此必须遵守：
1. 所有提示词中必须加入 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."
2. 图中涉及节目、作品、人物关系等标签全部用英文
3. 每张配图必须提供「图片说明」字段，用中文描述图中展示的核心信息
4. 图片说明不得超过 40 字"""


IMAGE_STYLE_GUIDES = {
    "tech": TECH_IMAGE_PROMPT,
    "biz": BIZ_IMAGE_PROMPT,
    "movie": MOVIE_IMAGE_PROMPT,
    "variety": VARIETY_IMAGE_PROMPT,
    "psych": PSYCH_IMAGE_PROMPT,
    "hot": HOT_IMAGE_PROMPT,
    "ent_hot": ENTERTAINMENT_HOT_IMAGE_PROMPT,
}


def _clean_chinese_from_prompts(content: str) -> str:
    if not content:
        return content
    result = []
    pos = 0
    for m in re.finditer(r'\*\*完整提示词\*\*[：:]\s*', content):
        start = m.end()
        end_match = re.search(r'(?:\n\s*\n|\n\*\*|\n---|\Z)', content[start:])
        end = start + (end_match.start() if end_match else len(content) - start)
        prefix = content[pos:m.start()]
        raw = content[start:end]
        pure = re.sub(r'[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef，。、；：！？【】《》（）‘’“”]', '', raw)
        result.append(prefix)
        result.append(content[m.start():start])
        result.append(pure)
        pos = end
    result.append(content[pos:])
    return "".join(result)


def _is_gateway_timeout_error(error: Exception) -> bool:
    text = str(error).lower()
    return "504 gateway time-out" in text or "gateway timeout" in text or "<html>" in text


def _is_transient_image_error(error: Exception) -> bool:
    text = f"{type(error).__name__}: {error}".lower()
    transient_signals = [
        "apiconnectionerror",
        "connection error",
        "connecttimeout",
        "readtimeout",
        "timeout",
        "temporarily unavailable",
        "bad gateway",
        "gateway timeout",
        "504",
        "503",
        "502",
        "<html>",
    ]
    return any(signal in text for signal in transient_signals)


def _compact_article_for_images(draft: str, limit: int) -> str:
    text = re.sub(r"\n{3,}", "\n\n", draft or "").strip()
    if len(text) <= limit:
        return text

    title = text.splitlines()[0].strip() if text.splitlines() else ""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    head = "\n\n".join(paragraphs[:5])
    tail = "\n\n".join(paragraphs[-2:]) if len(paragraphs) > 5 else ""
    compact = f"{title}\n\n{head}\n\n{tail}".strip()
    return compact[:limit]


def _has_usable_image_prompt(content: str) -> bool:
    if not content:
        return False
    has_cover = "封面图" in content
    has_note = any(label in content for label in ["图片说明", "配图说明", "图注"])
    has_prompt = any(label in content for label in ["完整提示词", "英文提示词", "Final Prompt", "Image Prompt", "Prompt"])
    prompt_like_count = len(re.findall(
        r"(?:\*\*)?(?:完整提示词|英文提示词|Final Prompt|Image Prompt|Prompt)(?:\*\*)?\s*[：:]",
        content,
        flags=re.I,
    ))
    return has_cover and has_note and has_prompt and prompt_like_count >= 1


ENGLISH_TEXT_RULE = (
    "All text in the image must be in English. Do NOT include any Chinese, "
    "Japanese, Korean or other non-English characters."
)


def _article_title(draft: str) -> str:
    for line in (draft or "").splitlines():
        title = line.strip().strip("#").strip()
        if title:
            return title[:60]
    return "文章主题"


def _strip_code_fence(text: str) -> str:
    text = (text or "").strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.S | re.I)
    return fence.group(1).strip() if fence else text


def _extract_json_payload(text: str) -> dict | None:
    text = _strip_code_fence(text)
    candidates = [text]
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidates.append(text[start:end + 1])
    for candidate in candidates:
        try:
            payload = json.loads(candidate)
            return payload if isinstance(payload, dict) else None
        except json.JSONDecodeError:
            continue
    return None


def _contains_cjk(text: str) -> bool:
    return bool(re.search(r"[\u3400-\u9fff\u3000-\u303f\uff00-\uffef]", text or ""))


def _clean_prompt_en(prompt: str, title: str, *, is_cover: bool = False) -> str:
    prompt = (prompt or "").strip()
    prompt = re.sub(r"[\u3400-\u9fff\u3000-\u303f\uff00-\uffef]+", " ", prompt)
    prompt = re.sub(r"\s+", " ", prompt).strip(" ,.;")
    if len(prompt) < 80 or not re.search(r"[A-Za-z]{4,}", prompt):
        prompt = (
            "premium editorial image inspired by a key analytical layer of the article, "
            "clear central subject, layered background, modern media composition, "
            "highly detailed, photorealistic, 8K, cinematic lighting, no watermark"
        )
    prompt = re.sub(r"[\u3400-\u9fff\u3000-\u303f\uff00-\uffef]+", " ", prompt)
    prompt = re.sub(r"\s+", " ", prompt).strip(" ,.;")
    quality_suffix = (
        "16:9 horizontal editorial composition, thumbnail-safe strong focal point, "
        "clear foreground-middle-background layers, premium technology business media aesthetic, "
        "high contrast but not cluttered, no watermark, no logo, no random letters, no gibberish text"
        if is_cover else
        "16:9 horizontal editorial illustration or infographic composition, clear visual hierarchy, "
        "one idea per image, readable structure, professional technology business media aesthetic, "
        "no watermark, no logo, no random letters, no gibberish text"
    )
    if "16:9" not in prompt and "horizontal" not in prompt.lower():
        prompt = f"{prompt}. {quality_suffix}"
    if "all text in the image must be in english" not in prompt.lower():
        prompt = f"{prompt}. {ENGLISH_TEXT_RULE}"
    return prompt


def _target_inline_image_count(draft: str) -> int:
    text = draft or ""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if len(p.strip()) > 18]
    headings = re.findall(r"(?m)^\s{0,3}#{1,3}\s+\S+|^\s{0,3}\*\*[^*\n]{2,40}\*\*", text)
    analysis_signals = [
        "原因", "逻辑", "影响", "趋势", "竞争", "商业模式", "用户", "产品", "技术",
        "行业", "数据", "对比", "风险", "机会", "案例", "转折", "结论",
    ]
    signal_count = sum(1 for kw in analysis_signals if kw in text)
    score = len(text) + len(paragraphs) * 90 + len(headings) * 180 + signal_count * 120
    if len(text) >= 2600 or len(paragraphs) >= 10 or score >= 2600:
        return 4
    if len(text) >= 1200 or len(paragraphs) >= 6 or score >= 1300:
        return 3
    return 2


def _text_value(item: dict, *keys: str) -> str:
    for key in keys:
        value = item.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _clean_anchor_text(text: str, limit: int = 24) -> str:
    for part in re.split(r"[，。！？；：,!?;:]", text or ""):
        part = re.sub(r"[#>*`_\-\[\]（）()「」『』“”\"']+", "", part)
        part = re.sub(r"\s+", "", part).strip()
        if 6 <= len(part) <= limit:
            return part
    text = re.sub(r"[#>*`_\-\[\]（）()「」『』“”\"']+", "", text or "")
    text = re.sub(r"\s+", "", text)
    text = re.sub(r"[。！？!?；;，,：:]+$", "", text)
    return text[:limit]


def _normalize_for_match(text: str) -> str:
    return re.sub(r"\s+", "", re.sub(r"[#>*`_\-\[\]（）()「」『』“”\"']", "", text or ""))


def _extract_quoted_anchor(text: str) -> str:
    m = re.search(r"「(.+?)」", text or "")
    return m.group(1).strip() if m else ""


def _anchor_exists_in_draft(anchor: str, draft: str) -> bool:
    anchor = _normalize_for_match(anchor)
    if not anchor:
        return False
    return anchor in _normalize_for_match(draft)


def _locate_anchor_in_draft(anchor: str, draft: str) -> str:
    norm_anchor = _normalize_for_match(anchor)
    if not norm_anchor:
        return ""
    current_heading = "正文开头"
    heading_index = 0
    para_index = 0
    for block in re.split(r"\n\s*\n", draft or ""):
        block = block.strip()
        if not block:
            continue
        heading_match = re.match(r"^(#{1,3})\s+(.+)$", block)
        if heading_match:
            hashes, heading = heading_match.group(1), heading_match.group(2).strip()
            if not heading.startswith("标题备选"):
                current_heading = heading
                if len(hashes) >= 2:
                    heading_index += 1
                para_index = 0
            continue
        clean_block = re.sub(r"\s+", " ", block)
        if len(clean_block) <= 18:
            continue
        para_index += 1
        if norm_anchor in _normalize_for_match(clean_block):
            heading = _clean_anchor_text(current_heading, 18) or "正文"
            prefix = f"第{heading_index}个小标题" if heading_index else "正文标题"
            return f"{prefix}《{heading}》下，第{para_index}段后｜定位原文：「{anchor}」"
    return ""


def _is_vague_insert_position(text: str) -> bool:
    text = (text or "").strip()
    vague_patterns = [
        r"第\s*\d+\s*个?核心段落之后",
        r"文章.*之后",
        r"核心判断之后",
        r"开头之后",
        r"中间位置",
        r"结尾之前",
    ]
    return not text or len(text) < 8 or any(re.search(p, text) for p in vague_patterns)


def _normalize_insert_position(raw: str, fallback_position: str, *, is_cover: bool, draft: str = "") -> str:
    if is_cover:
        return "信息流封面，不插入正文"
    raw = (raw or "").strip()
    if _is_vague_insert_position(raw):
        return fallback_position
    if "「" in raw and "」" in raw:
        anchor = _extract_quoted_anchor(raw)
        if draft and not _anchor_exists_in_draft(anchor, draft):
            return fallback_position
        located = _locate_anchor_in_draft(anchor, draft) if draft else ""
        if located:
            return located
        return raw
    return fallback_position


def _normalize_image_item(
    item: dict,
    title: str,
    index: int,
    *,
    is_cover: bool,
    fallback_focus: str = "",
    fallback_position: str = "",
    draft: str = "",
) -> dict:
    item = item if isinstance(item, dict) else {}
    default_title = "封面图" if is_cover else f"配图 {index}"
    image_core = _text_value(item, "image_core", "core", "画面核心", "visual_core")
    if not image_core:
        image_core = fallback_focus or f"围绕「{title}」呈现核心信息"
    note = _text_value(item, "image_note", "note", "caption", "图片说明", "配图说明")
    if not note:
        note = image_core[:38]
    return {
        "title": _text_value(item, "title", "name") or default_title,
        "type": _text_value(item, "type", "kind", "类型") or ("封面图" if is_cover else "信息图 / 概念解释图"),
        "insert_position": _normalize_insert_position(
            _text_value(item, "insert_position", "position", "插入位置"),
            fallback_position or f"放在「{_clean_anchor_text(fallback_focus) or title}」之后",
            is_cover=is_cover,
            draft=draft,
        ),
        "service": _text_value(item, "service", "purpose", "服务内容") or ("吸引点击并概括文章主题" if is_cover else f"帮助读者理解文章第 {index} 个关键层次"),
        "image_core": image_core,
        "visual_style": _text_value(item, "visual_style", "style", "视觉风格") or "高质量编辑视觉 / 摄影合成 / 信息图",
        "subject": _text_value(item, "subject", "主体") or "主题关键词、核心场景、象征性视觉元素",
        "composition": _text_value(item, "composition", "构图") or "中心主体，层级清晰，小图预览时可辨识",
        "color": _text_value(item, "color", "palette", "色彩方案") or "深色背景，蓝紫青高光",
        "lighting": _text_value(item, "lighting", "光线氛围") or "cinematic lighting, soft glow, high contrast",
        "feed_fit": _text_value(item, "feed_fit", "信息流适配") or "主体明确，留白充足，缩略图可辨识",
        "image_note": note[:46],
        "prompt_en": _clean_prompt_en(
            _text_value(item, "prompt_en", "prompt", "完整提示词", "英文提示词"),
            fallback_focus or title,
            is_cover=is_cover,
        ),
    }


def _fallback_inline_slots(draft: str, count: int) -> list[dict]:
    title = _article_title(draft)
    fallback_anchors = ["核心观点", "商业模式", "渠道竞争", "风险判断"]
    defaults = [
        f"拆解「{title}」背后的核心逻辑",
        f"展示「{title}」涉及的关键角色与关系",
        f"对比「{title}」带来的变化和影响",
        f"总结「{title}」的趋势、风险与机会",
    ]
    paragraphs = []
    current_heading = "正文开头"
    heading_index = 0
    para_index = 0
    order = 0
    for block in re.split(r"\n\s*\n", draft or ""):
        block = block.strip()
        if not block:
            continue
        heading_match = re.match(r"^(#{1,3})\s+(.+)$", block)
        if heading_match:
            hashes, heading = heading_match.group(1), heading_match.group(2).strip()
            current_heading = heading
            if len(hashes) >= 2:
                heading_index += 1
            para_index = 0
            continue
        if block.startswith("## 标题备选") or block.startswith("# 标题备选"):
            continue
        clean_block = re.sub(r"\s+", " ", block)
        if len(clean_block) > 18:
            para_index += 1
            order += 1
            paragraphs.append({
                "text": clean_block,
                "heading": current_heading,
                "heading_index": heading_index,
                "para_index": para_index,
                "order": order,
            })
    slots = []
    candidates = paragraphs[1:] if len(paragraphs) > count else paragraphs

    def spread_pick(items: list[dict], need: int) -> list[dict]:
        if not items or need <= 0:
            return []
        groups = []
        seen = set()
        for item in items:
            key = (item["heading_index"], item["heading"])
            if key not in seen:
                groups.append(key)
                seen.add(key)

        selected = []
        selected_orders = set()
        if len(groups) <= 1:
            indexes = [round(i * (len(items) - 1) / max(need - 1, 1)) for i in range(min(need, len(items)))]
            for idx in indexes:
                picked = items[idx]
                if picked["order"] not in selected_orders:
                    selected.append(picked)
                    selected_orders.add(picked["order"])
            return sorted(selected[:need], key=lambda p: p["order"])

        if len(groups) >= need:
            group_indexes = [round(i * (len(groups) - 1) / max(need - 1, 1)) for i in range(need)]
            for gi in group_indexes:
                group_key = groups[gi]
                group_items = [p for p in items if (p["heading_index"], p["heading"]) == group_key]
                picked = group_items[min(len(group_items) // 2, len(group_items) - 1)]
                selected.append(picked)
                selected_orders.add(picked["order"])
        else:
            for group_key in groups:
                group_items = [p for p in items if (p["heading_index"], p["heading"]) == group_key]
                picked = group_items[min(len(group_items) // 2, len(group_items) - 1)]
                selected.append(picked)
                selected_orders.add(picked["order"])

        remaining = [p for p in items if p["order"] not in selected_orders]
        while len(selected) < need and remaining:
            slot = len(selected)
            idx = round(slot * (len(remaining) - 1) / max(need - 1, 1))
            picked = remaining.pop(max(0, min(idx, len(remaining) - 1)))
            selected.append(picked)
            selected_orders.add(picked["order"])

        return sorted(selected[:need], key=lambda p: p["order"])

    picked_paragraphs = spread_pick(candidates, count)
    for paragraph in picked_paragraphs:
        clean = re.sub(r"[#>*`-]+", "", paragraph["text"]).strip()
        if clean:
            anchor = _clean_anchor_text(clean, 24)
            if not anchor:
                anchor = fallback_anchors[len(slots) % len(fallback_anchors)]
            heading = _clean_anchor_text(paragraph["heading"], 18) or "正文"
            prefix = f"第{paragraph['heading_index']}个小标题" if paragraph["heading_index"] else "正文标题"
            slots.append({
                "focus": clean[:42],
                "position": f"{prefix}《{heading}》下，第{paragraph['para_index']}段后｜定位原文：「{anchor}」",
            })
    for default in defaults:
        anchor = _clean_anchor_text(default, 20)
        if not anchor:
            anchor = fallback_anchors[len(slots) % len(fallback_anchors)]
        slots.append({
            "focus": default,
            "position": f"正文中找到「{anchor}」后插入｜定位原文：「{anchor}」",
        })
    return slots[:count]


def _normalize_image_plan(payload: dict | None, draft: str, account: str, target_inline_count: int | None = None) -> dict | None:
    if not isinstance(payload, dict):
        return None
    title = _article_title(draft)
    target_inline_count = max(2, min(4, target_inline_count or _target_inline_image_count(draft)))
    cover = payload.get("cover") or payload.get("封面图")
    inline = payload.get("inline_images") or payload.get("images") or payload.get("文中配图") or []
    if isinstance(inline, dict):
        inline = [inline]
    if not isinstance(inline, list):
        inline = []

    if cover is None and inline:
        cover = inline.pop(0)
    if cover is None:
        return None

    slots = _fallback_inline_slots(draft, target_inline_count)
    normalized_inline = []
    for idx in range(target_inline_count):
        item = inline[idx] if idx < len(inline) else {}
        item = dict(item) if isinstance(item, dict) else {}
        for key in ("insert_position", "position", "插入位置"):
            item.pop(key, None)
        normalized_inline.append(
            _normalize_image_item(
                item,
                title,
                idx + 1,
                is_cover=False,
                fallback_focus=slots[idx]["focus"],
                fallback_position=slots[idx]["position"],
                draft=draft,
            )
        )

    plan = {
        "cover": _normalize_image_item(cover, title, 0, is_cover=True, draft=draft),
        "inline_images": normalized_inline,
        "account": account,
    }
    prompts = [plan["cover"]["prompt_en"], *(img["prompt_en"] for img in normalized_inline)]
    if any(_contains_cjk(prompt) for prompt in prompts):
        return None
    return plan


def _image_plan_to_markdown(plan: dict) -> str:
    cover = plan["cover"]
    lines = [
        "## 封面图",
        "",
        f"**类型**：{cover['type']}",
        f"**画面核心**：{cover['image_core']}",
        f"**视觉风格**：{cover['visual_style']}",
        f"**主体**：{cover['subject']}",
        f"**构图**：{cover['composition']}",
        f"**色彩方案**：{cover['color']}",
        f"**光线氛围**：{cover['lighting']}",
        f"**信息流适配**：{cover['feed_fit']}",
        f"**图片说明**：{cover['image_note']}",
        f"**完整提示词**：{cover['prompt_en']}",
        "",
        "---",
        "",
        "## 文中配图",
        "",
    ]
    for idx, item in enumerate(plan["inline_images"], 1):
        lines.extend([
            f"🖼️ 配图 {idx}",
            "",
            f"**类型**：{item['type']}",
            f"**插入位置**：{item['insert_position']}",
            f"**服务内容**：{item['service']}",
            f"**画面核心**：{item['image_core']}",
            f"**主体**：{item['subject']}",
            f"**构图**：{item['composition']}",
            f"**色彩方案**：{item['color']}",
            f"**图片说明**：{item['image_note']}",
            f"**完整提示词**：{item['prompt_en']}",
            "",
        ])
    return "\n".join(lines).strip()


def _structured_image_prompt_system(image_key: str, inline_count: int) -> str:
    style_hint = {
        "tech": "科技商业编辑视觉，偏3D渲染、产品场景、信息图、数据关系图。",
        "biz": "商业财经编辑视觉，偏高质量摄影合成、数据可视化、行业格局图。",
        "movie": "电影评论视觉，偏电影感摄影、人物情绪、场景叙事。",
        "variety": "综艺娱乐视觉，偏舞台灯光、节目现场、观众讨论氛围。",
        "psych": "心理科普视觉，偏温和解释图、概念可视化、柔和插画。",
        "hot": "热点快评视觉，偏新闻纪实、对比图、简洁信息图。",
        "ent_hot": "娱乐热点视觉，偏娱乐新闻摄影、媒体封面、舞台氛围。",
    }.get(image_key, "现代编辑视觉，清晰主体，高信息密度。")
    return f"""你是头条号资深视觉编辑。请只输出合法 JSON，不要输出 Markdown，不要解释。

目标：为文章生成稳定可解析的配图方案，固定 1 张封面图 + {inline_count} 张文中配图，总图数 {inline_count + 1} 张。
视觉方向：{style_hint}

必须遵守：
1. 输出必须是一个 JSON object，顶层只包含 cover 和 inline_images。
2. cover 是 object；inline_images 必须是长度为 {inline_count} 的数组，不能少于 {inline_count} 张，也不要多于 {inline_count} 张。
3. 每张图必须包含：type, image_core, visual_style, subject, composition, color, lighting, image_note, prompt_en。
4. 文中配图还必须包含 insert_position 和 service。
5. insert_position 必须写成“第X个小标题《小标题名》下，第Y段后｜定位原文：「原文短句」”。其中「原文短句」必须逐字来自文章正文，长度 8-24 个中文字符，方便用户复制 Ctrl+F 搜索。不要写“核心判断之后”“文章中段”“某段之后”这种模糊位置。
6. image_note 必须是中文，40 字以内。
7. prompt_en 必须是完整英文绘图提示词，不能含任何中文、日文、韩文字符。
8. prompt_en 必须包含：画面主体、环境、构图、镜头/视角、光线、色彩、质感、质量词、负面约束。
9. prompt_en 末尾必须包含：{ENGLISH_TEXT_RULE}
10. {inline_count} 张文中配图必须覆盖全文前段、中段、后段的不同分析维度，不能全部围绕同一个小标题或同一个段落，不能只是换一种说法重复同一张图。
11. 不要虚构不存在的具体数据；不确定时用抽象可视化表达。
"""


def _call_image_prompt_json_model(client: OpenAI, draft_sample: str, image_key: str, inline_count: int, max_tokens: int):
    inline_template = {
        "type": "中文，配图类型",
        "insert_position": "第X个小标题《小标题名》下，第Y段后｜定位原文：「原文短句」，短句必须逐字来自文章正文",
        "service": "中文，这张图服务哪段内容或哪一层分析",
        "image_core": "中文，说明画面核心",
        "visual_style": "中文，视觉风格",
        "subject": "中文，主体",
        "composition": "中文，构图",
        "color": "中文，色彩方案",
        "lighting": "中文，光线氛围",
        "image_note": "中文，40字以内",
        "prompt_en": "English prompt only, include subject, environment, composition, camera angle, lighting, color palette, texture, quality terms, negative constraints, 16:9 horizontal composition"
    }
    schema_hint = {
        "cover": {
            "type": "封面图",
            "image_core": "中文，说明画面核心",
            "visual_style": "中文，视觉风格",
            "subject": "中文，主体",
            "composition": "中文，构图",
            "color": "中文，色彩方案",
            "lighting": "中文，光线氛围",
            "image_note": "中文，40字以内",
            "prompt_en": "English prompt only, include subject, environment, composition, camera angle, lighting, color palette, texture, quality terms, negative constraints, 16:9 horizontal composition"
        },
        "inline_images": [inline_template for _ in range(inline_count)]
    }
    return client.chat.completions.create(
        model=config.MODEL,
        messages=[
            {"role": "system", "content": _structured_image_prompt_system(image_key, inline_count)},
            {"role": "user", "content": f"""文章内容：
{draft_sample}

请严格按这个 JSON 形状输出，字段名不要变化；inline_images 必须正好 {inline_count} 项。
特别注意：每个 insert_position 都必须引用文章中的原文短句，格式必须是“第X个小标题《小标题名》下，第Y段后｜定位原文：「……」”，「……」必须能在文章中 Ctrl+F 搜到。不同配图要尽量覆盖不同小标题；不要都放在同一个小标题下。
{json.dumps(schema_hint, ensure_ascii=False, indent=2)}"""},
        ],
        temperature=0.35,
        max_tokens=max_tokens,
    )


def _repair_image_json(client: OpenAI, broken_content: str, draft: str, image_key: str, inline_count: int):
    title = _article_title(draft)
    return client.chat.completions.create(
        model=config.MODEL,
        messages=[
            {"role": "system", "content": _structured_image_prompt_system(image_key, inline_count)},
            {"role": "user", "content": f"""下面是一次不稳定的配图输出，请修复为合法 JSON。

文章标题：{title}

坏输出：
{broken_content[:4000]}

要求：不要解释，只输出 JSON；必须有 1 个 cover 和 {inline_count} 个 inline_images；insert_position 必须是“第X个小标题《小标题名》下，第Y段后｜定位原文：「原文短句」”，且原文短句必须能在文章中找到；prompt_en 必须纯英文且包含构图、镜头、光线、色彩、质感、负面约束。"""},
        ],
        temperature=0.15,
        max_tokens=900 + inline_count * 520,
    )


def _fallback_image_prompts(draft: str, account: str) -> str:
    title = next((line.strip("# ").strip() for line in (draft or "").splitlines() if line.strip()), "文章主题")
    title = title[:48]
    style = {
        "科技": "futuristic editorial technology visual, clean 3D render, cyan and violet lighting",
        "商业": "premium business editorial visual, data dashboard atmosphere, blue and gold lighting",
        "影评": "cinematic editorial still, dramatic lighting, realistic film poster mood",
        "综艺": "bright entertainment show editorial visual, energetic stage lighting, vivid colors",
        "娱乐热点": "entertainment news editorial cover, cinematic media lighting, vivid stage atmosphere",
        "心理科普": "warm psychology explainer visual, calm blue-green palette, soft 3D illustration",
        "泛热点": "news editorial visual, realistic scene, high contrast lighting",
        "热点": "news editorial visual, realistic scene, high contrast lighting",
    }.get(account, "modern editorial visual, clean composition, cinematic lighting")
    english_rule = "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."
    inline_count = _target_inline_image_count(draft)
    slots = _fallback_inline_slots(draft, inline_count)
    inline_blocks = []
    for idx, slot in enumerate(slots, 1):
        focus = slot["focus"]
        inline_blocks.append(f"""🖼️ 配图 {idx}

**类型**：信息图 / 概念解释图
**插入位置**：{slot["position"]}
**服务内容**：帮助读者理解「{focus}」
**画面核心**：{focus}
**主体**：关键变量、箭头关系、简洁图形模块
**构图**：横向信息图布局，层级清晰
**色彩方案**：深色底，蓝紫高光，少量青色强调
**图片说明**：解释文章里的第 {idx} 层关键逻辑
**完整提示词**：clean editorial infographic explaining a key analytical layer of a technology business article, modular layout with three to five abstract data blocks, simple arrows, clear left-to-right structure, dark navy background with blue violet and cyan accents, subtle glass highlights, top-down isometric camera angle, high readability, professional technology business media aesthetic, 16:9 horizontal composition, highly detailed, 8K, crisp composition, no watermark, no logo, no random letters, no gibberish text. {english_rule}""")
    return f"""## 封面图

**画面核心**：围绕「{title}」制作一张信息流封面。
**视觉风格**：高质量编辑视觉 / 摄影合成 / 信息图
**主体**：主题关键词、核心场景、象征性视觉元素
**构图**：中心主体，背景保留层次，小图预览时主体清晰
**色彩方案**：深色背景，紫色到青色或蓝色高光
**光线氛围**：cinematic lighting, soft glow, high contrast
**信息流适配**：主体明确，留白充足，缩略图可辨识
**图片说明**：围绕文章核心主题的封面视觉
**完整提示词**：{style}, centered main subject inspired by a technology business article, premium editorial cover image, clear focal point, layered foreground-middle-background depth, dramatic but clean cinematic lighting, dark navy background with cyan and violet rim lights, medium close-up camera angle, high contrast, thumbnail-safe composition, highly detailed, photorealistic, 8K, no clutter, no watermark, no logo, no random letters, no gibberish text. {english_rule}

---

## 文中配图

{chr(10).join(inline_blocks)}

---

**备注**：模型接口超时，以上为本地兜底配图方案；建议人工按终稿细节再微调提示词。"""


def _call_image_prompt_model(client: OpenAI, system_prompt: str, draft_sample: str, image_count_instruction: str, design_requirements: str, max_tokens: int):
    return client.chat.completions.create(
        model=config.MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"""为以下文章设计配图方案。

文章内容：
{draft_sample}

{image_count_instruction}

{design_requirements}

【⚠️ 严正警告 — 完整提示词必须纯英文】
**完整提示词（英文提示词）中绝对不能出现中文字符！**
AI 绘画工具对中文支持极差，任何中文都会渲染成乱码，导致整张配图作废。
因此：
1. **完整提示词**字段中的文字必须全部是英文，包含零个中文字符
2. 所有中文描述（包括术语解释、画面说明）只能写在**图片说明**字段中
3. **完整提示词**中涉及的公司名、产品名、术语等，全部使用英文表述
4. 在**完整提示词**末尾必须加上: "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."""},
        ],
        temperature=0.65,
        max_tokens=max_tokens,
    )


def generate_image_prompts(draft: str, account: str = "科技") -> str:
    if not config.API_KEY:
        return "【错误】未配置 API_KEY"
    try:
        accts = getattr(config, "ACCOUNTS", {})
        acct_cfg = accts.get(account, {})
        image_key = acct_cfg.get("image_prompt_key", "tech")
        inline_count = _target_inline_image_count(draft)

        client = OpenAI(api_key=config.API_KEY, base_url=config.BASE_URL, timeout=90, max_retries=1)
        last_content = ""

        try:
            response = _call_image_prompt_json_model(
                client,
                _compact_article_for_images(draft, 2200),
                image_key,
                inline_count,
                max_tokens=1100 + inline_count * 650,
            )
            last_content = response.choices[0].message.content or ""
        except Exception as first_error:
            if not _is_transient_image_error(first_error):
                raise
            logger.warning(f"配图提示词接口临时失败，使用结构化短稿重试: {type(first_error).__name__}: {first_error}")
            time.sleep(1)
            try:
                response = _call_image_prompt_json_model(
                    client,
                    _compact_article_for_images(draft, 1200),
                    image_key,
                    inline_count,
                    max_tokens=900 + inline_count * 520,
                )
                last_content = response.choices[0].message.content or ""
            except Exception as second_error:
                logger.error(f"配图提示词重试仍失败，已返回本地兜底方案: {type(second_error).__name__}: {second_error}")
                return _fallback_image_prompts(draft, account)

        plan = _normalize_image_plan(_extract_json_payload(last_content), draft, account, inline_count)
        if plan:
            logger.info(f"配图提示词生成完成(JSON结构化)，文中配图 {inline_count} 张")
            return _image_plan_to_markdown(plan)

        if last_content:
            logger.warning("配图提示词结构不完整，尝试调用模型修复 JSON")
            try:
                repaired = _repair_image_json(client, last_content, draft, image_key, inline_count)
                repair_content = repaired.choices[0].message.content or ""
                plan = _normalize_image_plan(_extract_json_payload(repair_content), draft, account, inline_count)
                if plan:
                    logger.info(f"配图提示词生成完成(JSON修复)，文中配图 {inline_count} 张")
                    return _image_plan_to_markdown(plan)
            except Exception as repair_error:
                logger.warning(f"配图提示词 JSON 修复失败: {type(repair_error).__name__}: {repair_error}")

        logger.warning("配图提示词模型返回内容无法结构化，已返回本地兜底方案")
        return _fallback_image_prompts(draft, account)
    except Exception as e:
        if _is_transient_image_error(e):
            logger.error(f"配图提示词生成失败: {type(e).__name__}: {e}，已返回本地兜底方案")
            return _fallback_image_prompts(draft, account)
        logger.error(f"配图提示词生成失败: {e}")
        return _fallback_image_prompts(draft, account)


def _image_design_requirements(image_key: str) -> str:
    reqs = {
        "tech": """【设计要求】
- 封面图必须具备信息流冲击力：小图预览时主体清晰、色彩鲜明、有视觉焦点
- 科技类首选3D渲染风格或高清摄影合成，避免低质插画
- 文中配图类型多样化：信息图、对比图、流程图、场景还原图、数据可视化等，每张图根据它所服务的内容选最适合的类型
- 多张文中配图之间不要内容重复，各服务于不同的分析角度

【图片文字规范 — 必须遵守】
- 所有完整提示词（英文）中必须加入 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters." 这句话
- 图中涉及专业术语、品牌名、数据标签、标题文字等，全部用英文呈现
- 每张图必须提供「图片说明」字段，用中文写出图中展示的核心信息和专业术语含义，方便插入正文时同步展示（图片说明≤40字）
- 完整提示词必须丰富详细，包含主体/动作/环境/光照/风格/氛围/构图/镜头参数等维度，使用 highly detailed, photorealistic, 8K, cinematic lighting 等质量修饰词，确保可直接用于 Midjourney / DALL-E / Stable Diffusion 等 AI 绘画工具

输出格式：

## 封面图

**画面核心**：（一句话说明这张图表达什么）
**视觉风格**：3D渲染 / 摄影合成 / 概念插画 / 信息图
**主体**：（画面核心元素，多个用逗号分隔）
**构图**：（景别、视角、布局方式）
**色彩方案**：（主色+辅色+情绪基调）
**光线氛围**：
**信息流适配**：（小图预览时的辨识度说明）
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/动作/环境/光照/风格/氛围/构图/镜头参数，用 highly detailed, photorealistic, 8K 等质量词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

---

## 文中配图

🖼️ 配图 1

**类型**：信息图 / 对比图 / 场景还原 / 数据可视化 / 流程图
**插入位置**：（建议放在哪段内容之后，引用段落关键词以便定位）
**服务内容**：（这张图帮读者理解哪部分信息，引用原文关键词）
**画面核心**：
**主体**：
**构图**：
**色彩方案**：
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/动作/环境/光照/风格/氛围/构图/镜头参数，用 highly detailed, photorealistic, 8K 等质量词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

🖼️ 配图 2

**类型**：
**插入位置**：
**服务内容**：
**画面核心**：
**主体**：
**构图**：
**色彩方案**：
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/动作/环境/光照/风格/氛围/构图/镜头参数，用 highly detailed, photorealistic, 8K 等质量词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

---

**重要**：配图数量根据实际需要决定。如果文章内容只支撑 1 张文中配图，就只写 1 张；如果内容涵盖技术分析、商业模式、用户影响等多个维度，就每维度配 1 张，最多 4 张文中配图。""",
        "biz": """【设计要求】
- 封面图必须具备信息流冲击力：小图预览时主体清晰、色彩鲜明、有视觉焦点
- 商业/财经类首选3D渲染风格或高质量摄影合成，突出数据感和专业感
- 文中配图类型多样化：数据可视化、对比图、流程图、信息图、场景还原图等，每张图根据它所服务的内容选最适合的类型
- 多张文中配图之间不要内容重复，各服务于不同的分析角度
- 色彩方案建议偏蓝/金等商业稳重色调

【图片文字规范 — 必须遵守】
- 所有完整提示词（英文）中必须加入 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters." 这句话
- 图中涉及专业术语、品牌名、数据标签、标题文字等，全部用英文呈现
- 每张图必须提供「图片说明」字段，用中文写出图中展示的核心信息和专业术语含义，方便插入正文时同步展示（图片说明≤40字）
- 完整提示词必须丰富详细，包含主体/动作/环境/光照/风格/氛围/构图/镜头参数等维度，使用 highly detailed, photorealistic, 8K, cinematic lighting 等质量修饰词，确保可直接用于 Midjourney / DALL-E / Stable Diffusion 等 AI 绘画工具

输出格式：

## 封面图

**画面核心**：（一句话说明这张图表达什么）
**视觉风格**：3D渲染 / 摄影合成 / 信息图 / 概念插画
**主体**：（画面核心元素，多个用逗号分隔）
**构图**：（景别、视角、布局方式）
**色彩方案**：（主色+辅色+情绪基调）
**光线氛围**：
**信息流适配**：（小图预览时的辨识度说明）
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/动作/环境/光照/风格/氛围/构图/镜头参数，用 highly detailed, photorealistic, 8K 等质量词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

---

## 文中配图

🖼️ 配图 1

**类型**：数据可视化 / 对比图 / 场景还原 / 信息图 / 流程图
**插入位置**：（建议放在哪段内容之后，引用段落关键词以便定位）
**服务内容**：（这张图帮读者理解哪部分信息，引用原文关键词）
**画面核心**：
**主体**：
**构图**：
**色彩方案**：
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/动作/环境/光照/风格/氛围/构图/镜头参数，用 highly detailed, photorealistic, 8K 等质量词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

🖼️ 配图 2

**类型**：
**插入位置**：
**服务内容**：
**画面核心**：
**主体**：
**构图**：
**色彩方案**：
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/动作/环境/光照/风格/氛围/构图/镜头参数，用 highly detailed, photorealistic, 8K 等质量词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

---

**重要**：配图数量根据实际需要决定。如果文章内容只支撑 1 张文中配图，就只写 1 张；如果内容涵盖行业分析、商业模式、竞争格局、用户影响等多个维度，就每维度配 1 张，最多 4 张文中配图。""",
        "movie": """【设计要求】
- 封面图必须具备信息流冲击力，建议用电影质感摄影风格，人物表情或关键道具做视觉焦点
- 避免低质插画或生硬3D渲染，追求 Cinematic 电影感
- 文中配图类型：场景情绪还原、人物特写、对比图（改编前后/口碑对比）、叙事性画面
- 多张文中配图之间不要内容重复，各服务于不同角度（剧情、演技、导演手法、观众反馈等）

【图片文字规范 — 必须遵守】
- 所有完整提示词（英文）中必须加入 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."
- 图中涉及术语、剧名、评分等全部用英文呈现
- 每张图必须提供「图片说明」字段，用中文说明图中展示的核心信息（图片说明≤40字）
- 完整提示词必须丰富详细，包含主体/动作/环境/光照/风格/氛围/构图/镜头参数等维度，使用 highly detailed, photorealistic, 8K, cinematic lighting 等质量修饰词，确保可直接用于 Midjourney / DALL-E / Stable Diffusion 等 AI 绘画工具

输出格式：

## 封面图

**画面核心**：
**视觉风格**：电影级摄影 / 高对比光影 / 叙事性构图
**主体**：
**构图**：
**色彩方案**：（主色+辅色+情绪基调）
**光线氛围**：
**信息流适配**：（小图预览时的辨识度说明）
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/动作/环境/光照/风格/氛围/构图，用 high detail, photorealistic, 8K 等修饰词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

---

## 文中配图

🖼️ 配图 1

**类型**：场景还原 / 人物特写 / 对比图 / 叙事性画面
**插入位置**：
**服务内容**：
**画面核心**：
**主体**：
**构图**：
**色彩方案**：
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/环境/光照/风格/构图/镜头视角，用高质量修饰词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

🖼️ 配图 2

**类型**：
**插入位置**：
**服务内容**：
**画面核心**：
**主体**：
**构图**：
**色彩方案**：
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/环境/光照/风格/构图/镜头视角，用高质量修饰词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

---

**重要**：配图数量根据实际需要决定，最多4张文中配图。""",
        "variety": """【设计要求】
- 封面图必须具备信息流冲击力，建议用综艺节目质感摄影风格，突出节目活力和嘉宾情绪
- 避免低质插画或生硬合成，追求明亮活力的节目感
- 文中配图类型：节目场景还原、嘉宾互动画面、对比图（季与季对比/口碑对比）、花絮感画面
- 多张文中配图之间不要内容重复，各服务于不同角度（节目策划、嘉宾表现、观众反应等）

【图片文字规范 — 必须遵守】
- 所有完整提示词（英文）中必须加入 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."
- 图中涉及术语、节目名、标签等全部用英文呈现
- 每张图必须提供「图片说明」字段，用中文说明图中展示的核心信息（图片说明≤40字）
- 完整提示词必须丰富详细，包含主体/动作/环境/光照/风格/氛围/构图/镜头参数等维度，使用 highly detailed, photorealistic, 8K, cinematic lighting 等质量修饰词，确保可直接用于 Midjourney / DALL-E / Stable Diffusion 等 AI 绘画工具

输出格式：

## 封面图

**画面核心**：
**视觉风格**：综艺拍摄质感 / 明亮活力 / 色彩鲜明
**主体**：
**构图**：
**色彩方案**：（主色+辅色+情绪基调）
**光线氛围**：
**信息流适配**：（小图预览时的辨识度说明）
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/动作/环境/光照/风格/氛围/构图，用 high detail, photorealistic, 8K 等修饰词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

---

## 文中配图

🖼️ 配图 1

**类型**：场景还原 / 人物互动 / 对比图 / 叙事性画面
**插入位置**：
**服务内容**：
**画面核心**：
**主体**：
**构图**：
**色彩方案**：
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/环境/光照/风格/构图/镜头视角，用高质量修饰词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

🖼️ 配图 2

**类型**：
**插入位置**：
**服务内容**：
**画面核心**：
**主体**：
**构图**：
**色彩方案**：
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/环境/光照/风格/构图/镜头视角，用高质量修饰词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

---

**重要**：配图数量根据实际需要决定，最多4张文中配图。""",
        "psych": """【设计要求】
- 封面图：温和有质感，建议用柔光摄影或极简平面设计，色彩舒适（蓝/绿/米色系）
- 避免：大脑解剖图、黑暗压抑场景、恐怖电影风格
- 文中配图类型：概念可视化、温和场景插画、对比图、流程图、数据图表
- 风格关键词：clean flat illustration / soft gradient / gentle photography
- 多张图中不要内容重复

【图片文字规范 — 必须遵守】
- 所有完整提示词（英文）中必须加入 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."
- 图中涉及术语、研究名称、标签等全部用英文呈现
- 每张图必须提供「图片说明」字段，用中文说明图中展示的核心概念和专业术语（图片说明≤40字）
- 完整提示词必须丰富详细，包含主体/动作/环境/光照/风格/氛围/构图/镜头参数等维度，使用 highly detailed, photorealistic, 8K, cinematic lighting 等质量修饰词，确保可直接用于 Midjourney / DALL-E / Stable Diffusion 等 AI 绘画工具

输出格式：

## 封面图

**画面核心**：
**视觉风格**：扁平插画 / 柔和3D / 温暖摄影
**主体**：
**构图**：
**色彩方案**：（主色+辅色+情绪基调）
**光线氛围**：
**信息流适配**：（小图预览时的辨识度说明）
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/动作/环境/光照/风格/氛围/构图，用 high detail, photorealistic, 8K 等修饰词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

---

## 文中配图

🖼️ 配图 1

**类型**：概念可视化 / 温和插画 / 对比图 / 流程图
**插入位置**：
**服务内容**：
**画面核心**：
**主体**：
**构图**：
**色彩方案**：
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/环境/光照/风格/构图/镜头视角，用高质量修饰词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

🖼️ 配图 2

**类型**：
**插入位置**：
**服务内容**：
**画面核心**：
**主体**：
**构图**：
**色彩方案**：
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/环境/光照/风格/构图/镜头视角，用高质量修饰词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

---

**重要**：配图数量根据实际需要决定，最多4张文中配图。""",
        "hot": """【设计要求】
- 封面图必须具备信息流冲击力：小图预览时主体清晰、色彩鲜明、有视觉焦点
- 热点类首选新闻纪实摄影风格或高清合成，突出真实感和时效感
- 色彩方案建议高饱和、高对比，用暖色（红/橙/黄）强化紧迫感，用蓝色体现冷静分析
- 文中配图类型：新闻现场还原、信息图、对比图、数据可视化

【图片文字规范 — 必须遵守】
- 所有完整提示词（英文）中必须加入 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters." 这句话
- 图中涉及术语、品牌名、数据标签等全部用英文呈现
- 每张图必须提供「图片说明」字段，用中文写出图中展示的核心信息（图片说明≤40字）
- 完整提示词必须丰富详细，包含主体/动作/环境/光照/风格/氛围/构图/镜头参数等维度，使用 highly detailed, photorealistic, 8K, cinematic lighting 等质量修饰词

输出格式：

## 封面图

**画面核心**：（一句话说明这张图表达什么）
**视觉风格**：新闻摄影 / 高清合成 / 信息图 / 概念插画
**主体**：（画面核心元素，多个用逗号分隔）
**构图**：（景别、视角、布局方式）
**色彩方案**：（主色+辅色+情绪基调）
**光线氛围**：
**信息流适配**：（小图预览时的辨识度说明）
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/动作/环境/光照/风格/氛围/构图/镜头参数，用 highly detailed, photorealistic, 8K 等质量词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

---

## 文中配图

🖼️ 配图 1

**类型**：新闻现场 / 信息图 / 对比图 / 数据可视化
**插入位置**：（建议放在哪段内容之后，引用段落关键词以便定位）
**服务内容**：（这张图帮读者理解哪部分信息）
**画面核心**：
**主体**：
**构图**：
**色彩方案**：
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/动作/环境/光照/风格/氛围/构图/镜头参数，用 highly detailed, photorealistic, 8K 等质量词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

🖼️ 配图 2

**类型**：
**插入位置**：
**服务内容**：
**画面核心**：
**主体**：
**构图**：
**色彩方案**：
**图片说明**：（40字以内，说明核心信息和术语含义）
**完整提示词**：（英文，详细描述主体/动作/环境/光照/风格/氛围/构图/镜头参数，用 highly detailed, photorealistic, 8K 等质量词，末尾必须加上 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

---

**重要**：配图数量根据实际需要决定，最多3张文中配图。热点文章配图不宜过多。""",
    }
    return reqs.get(image_key, reqs["tech"])

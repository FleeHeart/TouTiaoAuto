from openai import OpenAI
import config
from utils import setup_logger

logger = setup_logger("image_prompt")

SYSTEM_PROMPT = """你是头条号资深视觉编辑，擅长为科技/商业类文章匹配高点击率配图。

你的核心能力：
1. 根据文章长度、主题密度和信息层级，动态决定配图数量（1张封面 + 1-4张文中配图 = 总共2-5张）
2. 封面图在信息流中小图清晰可辨、有冲击力
3. 文中配图和文字内容形成互补，不重复信息
4. 提示词结构完整，可直接用于 Midjourney / DALL-E / Stable Diffusion
5. 文中配图数量由文章内容决定：如果文章只有1个核心论点，1张文中配图足够；如果涉及多角度分析（技术+商业+用户影响），应配2-4张，每张服务一个独立的分析维度

【图片文字处理规范】
文中工具生成的图片在中文渲染上会有乱码问题，AI 绘画工具对中文支持不佳。
因此必须遵守以下规则：
1. 所有提示词中，必须明确要求"图中所有文字内容必须以英文呈现，不能出现任何中文、日文、韩文等非英文字符"
2. 图中若涉及专业术语、品牌名、数据标签等，全部使用英文表达
3. 每张配图必须提供「图片说明」字段，用中文描述图中展示的核心信息和专业术语含义，方便在正文中插入图片时同步展示文字说明，让读者即使不看图也能理解"""


def generate_image_prompts(draft: str) -> str:
    if not config.API_KEY:
        return "【错误】未配置 API_KEY"
    try:
        client = OpenAI(api_key=config.API_KEY, base_url=config.BASE_URL)

        draft_sample = draft[:4000]
        word_count = len(draft)
        has_multi_angles = any(kw in draft for kw in ["技术", "商业", "用户", "行业", "影响", "逻辑"])

        image_count_instruction = ""
        if word_count < 800:
            image_count_instruction = "这篇文章较短，适合 1 张封面 + 1 张文中配图 = 共 2 张。"
        elif word_count < 1500:
            if has_multi_angles:
                image_count_instruction = "这篇文章中等长度且涉及多角度分析，适合 1 张封面 + 2~3 张文中配图 = 共 3~4 张。"
            else:
                image_count_instruction = "这篇文章中等长度，适合 1 张封面 + 1~2 张文中配图 = 共 2~3 张。"
        else:
            if has_multi_angles:
                image_count_instruction = "这篇文章较长且涉及技术、商业、用户等多维度分析，适合 1 张封面 + 3~4 张文中配图 = 共 4~5 张。每张配图服务一个独立分析维度。"
            else:
                image_count_instruction = "这篇文章较长，适合 1 张封面 + 2~3 张文中配图 = 共 3~4 张。"

        response = client.chat.completions.create(
            model=config.MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"""为以下文章设计配图方案。

文章内容：
{draft_sample}

{image_count_instruction}

【设计要求】
- 封面图必须具备信息流冲击力：小图预览时主体清晰、色彩鲜明、有视觉焦点
- 科技/商业类首选3D渲染风格或高清摄影合成，避免低质插画
- 文中配图类型多样化：信息图、对比图、流程图、场景还原图、数据可视化等，每张图根据它所服务的内容选最适合的类型
- 多张文中配图之间不要内容重复，各服务于不同的分析角度

【图片文字规范 — 必须遵守】
- 所有完整提示词（英文）中必须加入 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters." 这句话
- 图中涉及专业术语、品牌名、数据标签、标题文字等，全部用英文呈现
- 每张图必须提供「图片说明」字段，用中文写出图中展示的核心信息和专业术语含义，方便插入正文时同步展示

输出格式：

## 封面图

**画面核心**：（一句话说明这张图表达什么）
**视觉风格**：3D渲染 / 摄影合成 / 概念插画 / 信息图
**主体**：（画面核心元素，多个用逗号分隔）
**构图**：（景别、视角、布局方式）
**色彩方案**：（主色+辅色+情绪基调）
**光线氛围**：
**信息流适配**：（小图预览时的辨识度说明）
**图片说明**：（中文，说明图中展示的核心信息和涉及的专业术语含义）
**完整提示词**：（英文提示词，必须包含 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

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
**图片说明**：（中文，说明图中展示的核心信息和涉及的专业术语含义，让读者不看图也能理解）
**完整提示词**：（英文提示词，必须包含 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

🖼️ 配图 2

**类型**：
**插入位置**：
**服务内容**：
**画面核心**：
**主体**：
**构图**：
**色彩方案**：
**图片说明**：（中文，说明图中展示的核心信息和涉及的专业术语含义）
**完整提示词**：（英文提示词，必须包含 "All text in the image must be in English. Do NOT include any Chinese, Japanese, Korean or other non-English characters."）

🖼️ 配图 3（如有需要）

...

🖼️ 配图 4（如有需要）

---

**重要**：配图数量根据实际需要决定。如果文章内容只支撑 1 张文中配图，就只写 1 张；如果内容涵盖技术分析、商业模式、用户影响等多个维度，就每维度配 1 张，最多 4 张文中配图。"""},
            ],
            temperature=0.75,
            max_tokens=3500,
        )
        content = response.choices[0].message.content
        logger.info(f"配图提示词生成完成")
        return content
    except Exception as e:
        logger.error(f"配图提示词生成失败: {e}")
        return f"【错误】配图提示词生成失败: {e}"

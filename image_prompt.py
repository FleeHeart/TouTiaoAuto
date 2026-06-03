from openai import OpenAI
import config
from utils import setup_logger

logger = setup_logger("image_prompt")

SYSTEM_PROMPT = """你是专业配图提示词工程师，擅长为文章构思高质量配图。
你需要根据文章内容，生成可直接用于 Midjourney / DALL-E / Stable Diffusion 的详细提示词。
同时你也是图文编辑，要明确告诉作者每张图片应该插入文章的哪个位置。"""


def generate_image_prompts(draft: str) -> str:
    if not config.API_KEY:
        return "【错误】未配置 API_KEY"
    try:
        client = OpenAI(api_key=config.API_KEY, base_url=config.BASE_URL)
        response = client.chat.completions.create(
            model=config.MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"""请为以下文章生成封面图提示词和 1-2 组文中配图提示词。

文章内容：
{draft[:3000]}

输出必须包含三部分：

## 封面提示词
用于文章封面，要求一眼能概括主题，适合今日头条信息流封面。需要包含：
- **画面主题**
- **主体**
- **构图**
- **风格**
- **色彩**
- **光线**
- **文字建议**：如适合加在封面上的短标题，不超过 12 个字；如果不建议加字，也要说明。
- **完整提示词**：一段可直接复制给图像生成模型的提示词。

## 文中配图建议
每组文中配图都要先说明：
- **建议插入位置**：例如“放在「事件背景」之后”“放在核心分析第 2 点之后”“放在「你的看法」之前”。
- **放置理由**：说明这张图为什么放这里，服务哪段内容。

每组文中配图提示词需要包含以下维度（用中文描述即可，但保留英文风格关键词）：
- **主体** (Subject)：画面核心内容
- **构图** (Composition)：镜头角度、景别、布局
- **风格** (Style)：摄影/插画/3D/扁平/写实等
- **色彩** (Color)：主色调、氛围色
- **光线** (Lighting)：自然光/戏剧光/霓虹光等
- **参考意向** (Reference)：类似某某电影/画作/摄影师的风格
- **完整提示词**：一段可直接复制给图像生成模型的提示词

输出格式：
## 封面提示词

**画面主题**：...
**主体**：...
**构图**：...
**风格**：...
**色彩**：...
**光线**：...
**文字建议**：...
**完整提示词**：...

---

## 文中配图建议

🖼️ 文中配图 1：[画面主题简述]

**建议插入位置**：...
**放置理由**：...
**主体**：...
**构图**：...
**风格**：...
**色彩**：...
**光线**：...
**参考意向**：...
**完整提示词**：...

---

🖼️ 文中配图 2：[画面主题简述]

**建议插入位置**：...
**放置理由**：...
**主体**：...
**构图**：...
**风格**：...
**色彩**：...
**光线**：...
**参考意向**：...
**完整提示词**：...

---"""},
            ],
            temperature=0.7,
            max_tokens=2600,
        )
        content = response.choices[0].message.content
        logger.info(f"配图提示词生成完成")
        return content
    except Exception as e:
        logger.error(f"配图提示词生成失败: {e}")
        return f"【错误】配图提示词生成失败: {e}"

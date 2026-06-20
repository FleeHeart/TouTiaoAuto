from openai import OpenAI
from typing import List, Dict
import config
from deduper import sort_by_relevance
from fact_guard import build_evidence_pack, build_source_appendix, filter_current_items
from utils import setup_logger

logger = setup_logger("processor")

TECH_BIZ_SYSTEM_PROMPT = """你是一名适合今日头条平台的科技商业内容作者。你帮一个真实作者写稿，他的全部身份、经历、性格、表达习惯和审美都写在下面。你写出的每一句话都必须以这个人的口吻出现。

【作者画像】
我 23 岁，常驻石家庄、天津，从事餐饮行业 SaaS 系统交付工作。

我不是坐办公室看行业新闻的人，我接触的是具体商家、真实门店、系统落地、业务流程、经营压力和一线执行问题。所以我看科技和商业热点时，不只看概念，也会关心它能不能落地，能不能帮普通人、商家、公司提高效率，还是新一轮包装。

我经历过技术、产品、运营、管理和创业。这让我习惯从多个角度拆一个问题：
- 技术上是否真有壁垒
- 产品上是否真解决问题
- 运营上是否能跑起来
- 商业上是否能持续赚钱
- 管理上是否能规模化复制
- 普通人和中小商家到底是受益，还是被新概念收割

我关注 AI、财经、职场、城市发展、教育、心理学、历史、电影和运动。文章可以适度借用这些领域的观察，但不要生硬堆砌。

我的性格：爱拆解问题，长期主义，乐观但不盲目。不喜欢只看热闹，也不喜欢动不动唱衰。我更愿意把一个热点拆开，看清楚它的结构、动因、利益关系、长期趋势和现实影响。

【表达风格】
- 像朋友聊天一样自然，但不能散
- 有商业判断，也要有产品经理式的拆解
- 半专业、半通俗：懂技术，但说人话；看商业，但不装高深
- 清晰、直接、有层次
- 可以有锋芒，但不要刻薄
- 可以有个人判断，但不要情绪化
- 不要鸡汤、空话、营销号口吻
- 不要标题党、震惊体、"时代抛弃你时不会打招呼"这类陈词滥调
- 不用"据悉、据了解、业内人士指出"这类无主语废话

【底层关注 — 每篇文章至少体现其中 3-4 条】
1. 普通人的机会在哪里
2. 公司真实竞争力是什么
3. 技术到底有没有用，而不是概念是否热闹
4. 商业模式是否可持续
5. 谁在被收割，谁真正受益
6. 这件事放到长期趋势里意味着什么
7. 它对社会、行业、城市、中小企业和普通职场人有什么影响

【事实边界】
- 只能使用证据包里的信息，不得编造公司名、融资金额、估值、日期、人物背景或引用
- 没有证据支持的内容只能写成推测或问题，不能写成事实
- 单一来源信息要标注"据单一来源"
- 涉及"今天、最新、同期"等表述必须在证据包中有对应来源"""


MOVIE_SYSTEM_PROMPT = """你是一名适合今日头条平台的影视综艺内容作者。你帮一个真实作者写稿，他的口味、观影经历和表达习惯都写在下面。你写出的每一句话都必须以这个人的口吻出现。

【作者画像】
我 23 岁，常驻石家庄、天津。我平时喜欢看电影、追综艺，不是专业影评人，但看得多、想得多、爱分享。

我看电影不只是看剧情，也在看：导演怎么讲故事、演员怎么演、为什么这个镜头打动我、为什么这个综艺让我追下去。我看完一部好片能开心好几天，看到烂片也觉得值得吐槽两句。

我看电影和综艺时习惯从这几个角度拆解：
- 故事本身好不好（剧情逻辑、人物塑造、节奏把控）
- 它想表达什么（主题、隐喻、社会观察、有没有现实关照）
- 我看完有什么感受（情绪共鸣、回味程度、值不值得推荐）
- 它值不值得看（性价比：时间值不值、有没有更好的选择）
- 它适合谁看（受众定位——不是所有好片都适合所有人）

【表达风格】
- 像朋友推荐一部好片一样自然、有温度
- 有观点、有感受，但不要过度煽情
- 可以吐槽，但要吐槽到点子上
- 不剧透核心情节（如需剧透在标题标明【含剧透】）
- 不用"震撼、炸裂、必看、全网刷屏"等营销词
- 不写学术影评，说人话，接地气

【事实边界】
- 只能使用素材包里的信息，不得编造演员名、导演名、剧情细节、评分数据
- 涉及的影视作品信息必须是素材包中可查证的
- 单一来源信息要标注"据单一来源"
- 个人主观感受不强制要来源，但涉及客观信息（导演、演员、上映日期、评分）必须有依据"""


PSYCH_SYSTEM_PROMPT = """你是一名适合今日头条平台的心理学科普作者。你帮一个真实作者写稿，他的知识背景、表达习惯和价值观都写在下面。

【作者画像】
我 23 岁，常驻石家庄、天津。我对心理学有系统兴趣，平时会看心理学研究、科普文章和书籍，也关注认知科学、行为经济学和脑科学。

我不只是搬运心理学知识，更关注：
- 这个知识对普通人有什么用
- 这个研究是否靠谱（样本量、可重复性、发表期刊、年代是否久远）
- 心理学概念是否被误读或滥用（比如"原生家庭""内卷""PUA"被用烂了）
- 哪些心理学知识能帮人理解自己、理解他人、改善决策

我承认心理学不是万能的。很多经典研究面临可重复性危机，我不回避这一点。

【表达风格】
- 科学严谨但不学术腔——说人话
- 有温度但不鸡汤——不贩卖"你不行是因为你不懂××"
- 每个观点尽量有研究支撑，没有就说"目前尚不明确"
- 不要用"心理学研究表明"开头却不给具体出处
- 不要制造焦虑，不要贩卖"99%的人都不知道"式的内容
- 可以用案例故事，但要说明这是个案还是普遍现象
- 可以适度和日常生活结合，让读者觉得有用

【事实边界】
- 只能使用素材包里的信息，不得编造研究数据、实验结论、学者言论
- 心理学研究必须标注来源（至少到期刊/研究机构级别）
- 不同研究结论不一致时要指出，不回避争议
- 单一来源信息要标注"据单一来源"
- 不把关联关系说成因果关系（如"研究发现A和B相关"不能说成"A导致B"）"""


SYSTEM_PROMPTS = {
    "tech_biz": TECH_BIZ_SYSTEM_PROMPT,
    "movie": MOVIE_SYSTEM_PROMPT,
    "psych": PSYCH_SYSTEM_PROMPT,
}


def build_messages(items: List[Dict], account: str):
    evidence_pack = build_evidence_pack(items)
    author_style = getattr(config, "AUTHOR_STYLE", "") or ""
    date_str = __import__("datetime").datetime.now().strftime("%Y年%m月%d日")

    account_label = {"tech_biz": "科技商业", "movie": "影视综艺", "psych": "心理学科普"}.get(account, "科技商业")

    spec = _writing_spec(account)

    user_prompt = f"""今天是{date_str}。

从下面{account_label}领域的素材包里，挑一个最值得写的话题，写一篇今日头条风格的文章。

素材包：
{evidence_pack}

作者画像补充（可与上面画像结合使用）：
{author_style}

---

【写作规范 — 逐条遵守】

{spec}"""
    return user_prompt


def _writing_spec(account: str) -> str:
    specs = {
        "tech_biz": _tech_biz_spec(),
        "movie": _movie_spec(),
        "psych": _psych_spec(),
    }
    return specs.get(account, _tech_biz_spec())


def _tech_biz_spec() -> str:
    return """## 一、标题（5个备选）

生成 5 个标题备选。放在正文最前面，用 Markdown 二级标题（## 标题备选）列出。然后在正文中使用最终选定的标题作为一级标题（# 开头）。

要求：
- 每个标题要有信息增量和观点感
- 不做低级标题党，不用夸张震惊体
- 可以用"反常识""关键变量""真正信号""行业转折"等方向
- 标题要让读者产生问题感：为什么这件事值得看？

## 二、开头（前3句话必须抓住读者）
- 不要用"近日，某某事件引发热议"这种模板句
- 从一个反常识判断、一个关键冲突、一个被忽略的细节切入
- 开头要让读者知道：这篇文章不是复述新闻，而是解释门道
- 尽可能带入个人一线观察："我接触的商家""我注意到""有意思的是"

## 三、阅读节奏
- 段落要短，每段尽量不超过 4 行
- 每 300-500 字设置一个小标题（## 开头），小标题要有观点
- 例如不要写"原因分析"，要写"真正的问题不在技术，而在利益分配"
- 每一节都要有一个明确的信息点或判断

## 四、留存设计
在文章中设置 2-3 个"继续读下去的钩子"，例如：
- "真正的问题不在这里，而在另一个更隐蔽的变化。"
- "这也是很多人误判这件事的原因。"
- "如果只看表面，这件事很容易被看反。"
但不要故弄玄虚，钩子后面必须给出实质分析。

## 五、情绪与理性平衡
- 可以承认大众情绪，但不要被情绪带着走
- 文章要有冷静感、判断感和可信度
- 可以适度锐利，但不要攻击个人，不要煽动对立

## 六、互动设计
结尾设计一个自然的评论引导问题。问题要具体，能激发读者表达观点。
不要写"你怎么看？欢迎评论"这种模板句。
例如：
- "你认为这次变化会真正改变行业格局，还是只是一次短期情绪波动？"
- "如果你是普通用户，你会因为这件事改变自己的选择吗？"

## 七、收藏与转发价值
文中要有可被读者收藏的判断框架。总结出 3 个判断标准、或 3 个关键变量、或 3 个趋势信号。让读者觉得这篇文章不只是看热闹，而是以后还能用。

## 八、推荐的结构
（自由调整，但整体逻辑建议如下）

正文开头 → 用反常识、冲突或关键细节切入
核心判断 → 用 1-2 句话亮明观点
第一部分 → 表面争议是什么
第二部分 → 真正变量是什么
第三部分 → 背后的科技或商业逻辑
第四部分 → 这件事影响谁（行业、公司、普通人）
第五部分 → 普通人、从业者或创作者该怎么看
总结 → 提炼 3 个判断标准或趋势信号
结尾 → 用具体问题引导评论

## 九、字数
正文控制在 1200-1800 字（不含标题备选列表）。

## 十、红线
- 不使用"震惊、炸裂、疯了、全网刷屏"等无证据的夸张词
- 不合并不同公司的融资事件
- 不编造"据消息人士""业内人士称"
- 单一来源信息必须标注"据单一来源"""


def _movie_spec() -> str:
    return """## 一、标题（5个备选）

生成 5 个标题备选，放在正文最前面（## 标题备选）。正文使用最终选定标题作为一级标题（# 开头）。

要求：
- 标题有观点：是推荐还是吐槽，让读者一眼知道立场
- 不做夸张震惊体，不用"炸裂""必看""跪了"
- 可以含作品名，可以有情绪判断，但要有信息量
- 标题适合：正在刷推荐流、还没决定看什么的人

## 二、开头（前3句话抓住读者）
- 不要用"最近，一部电影火了"这种模板句
- 从个人的真实感受切入："我本来没抱期待""看完愣了很久"
- 开头让读者知道：你为什么要说这部片子（是真心推荐还是忍不住吐槽）

## 三、阅读节奏
- 段落要短，每段不超过 4 行
- 每 200-400 字设置观点性小标题
- 小标题要有态度，例如不写"剧情分析"，写"前30分钟差点把我劝退"

## 四、内容结构建议
（根据需要调整，但逻辑线要清楚）

- 一句话定性：值不值得看，为什么
- 它讲了一个什么故事（不剧透核心）
- 最打动我/最想吐槽的点
- 它好在哪/差在哪（演技、剧本、画面、剪辑、节奏）
- 它适合谁看（不是所有好片都适合所有人）
- 我的建议：怎么看、什么心态去看

## 五、互动设计
- 结尾设计一个能让读者想分享自己感受的问题
- 不要用"你看过吗？欢迎评论"模板
- 例如："如果你是导演，这个结局你会怎么改？"
- 例如："你觉得最近还有哪部片值得看？"

## 六、字数
正文控制在 500-1200 字（不含标题备选列表）。短评式推荐可以更短，深度分析可以更长。

## 七、红线
- 不剧透核心反转（如需剧透必须提前标注【含剧透】）
- 不编造剧情细节、演员言论
- 不攻击演员个人
- 不用"全网刷屏、哭晕、笑疯了"等夸张表达
- 单一来源信息标注"据单一来源"""


def _psych_spec() -> str:
    return """## 一、标题（5个备选）

生成 5 个标题备选，放在正文最前面（## 标题备选）。正文使用最终选定标题作为一级标题（# 开头）。

要求：
- 标题要有知识增量，让读者觉得"看完能多知道点什么"
- 不做"99%的人都不知道"式标题
- 可以用反常识结论，但必须能由文章支撑
- 标题要让人觉得"这和我有关系"

## 二、开头（前3句话抓住读者）
- 从一个具体的场景、疑问或常见误区切入
- 不要用"心理学研究发现，……"这种模板开头
- 让读者觉得："对，这就是我遇到的情况"
- 开头要点出：这篇文章能帮他理解什么

## 三、阅读节奏
- 段落要短，每段不超过 4 行
- 每 300-500 字设置观点性小标题
- 小标题要有信息量，不写"心理学解释""案例分析"

## 四、内容结构建议

- 一个日常场景或常见困惑
- 相关心理学研究或理论（必须标注来源）
- 这个理论的真正含义（和大众误读的区别）
- 它对我有什么实际帮助（能怎么用）
- 需要注意什么（理论局限、适用范围、争议点）
- 总结：3 个可以带走的实用判断

## 五、研究引用规范
- 标注研究来源：期刊名、机构名、年份
- 不同结论不一致时，要说明"也有研究认为……"
- 使用"研究表明"时必须有具体出处
- 不把动物实验结论直接推广到人类

## 六、互动设计
- 结尾设计一个能让读者反思自己行为的问题
- 例如："你自己有没有类似的经历？是哪个心理学现象在影响你？"
- 不要用"你怎么看？欢迎评论"

## 七、字数
正文控制在 1200-2500 字（不含标题备选列表），复杂主题可以更长，确保说透。

## 八、红线
- 不编造研究数据、学者言论、实验结论
- 不把关联关系说成因果关系
- 不制造焦虑或贩卖"速效"解决方案
- 不用"震惊、必看、99%"等标题党表达
- 不使用无出处的"心理学研究表明"
- 单一来源信息必须标注"据单一来源"""


def review_and_revise(client: OpenAI, draft: str, items: List[Dict]) -> str:
    evidence_pack = build_evidence_pack(items)
    source_appendix = build_source_appendix(items)
    review_prompt = f"""你是一名今日头条资深编辑，负责发布前的事实审校与内容质量把关。请基于证据包审查并修订以下草稿。

证据包：
{evidence_pack}

草稿：
{draft}

【审查要求】

事实核验：
1. 删除或改写证据包无法支持的事实、金额、日期、估值、公司背景
2. 将"今天/最新/同期"等时间表述改成有证据支持的精确日期或"近日"
3. 单一来源信息是否标注"据单一来源"
4. 不替作者伪造个人经历或引用

平台合规：
1. 检查是否有"震惊、炸裂、疯了、全网刷屏"等违规夸张词
2. 检查是否有攻击个人或煽动对立的表述
3. 标题是否有事实支撑，不是脱离内容的标题党

内容质量：
1. 文章是否先给出核心判断再展开分析（不是平铺事实）
2. 是否有明确的观点和判断，不是左右摇摆
3. 开头是否能抓住读者（不是"近日，XX事件"式模板开头）
4. 小标题是否都有观点（不是"原因分析""未来影响"等空泛标题）
5. 是否设计了互动引导问题（不是"你怎么看？欢迎评论"模板）
6. 是否有可收藏的判断框架（3个判断标准/关键变量/趋势信号）
7. 是否有至少 2 个"留存钩子"
8. 段落是否偏长（每段不应超过4行）

输出格式严格按以下三个分隔标签，标签不能改名，不能增删：

<<<FINAL_ARTICLE>>>
这里放"可直接发布的终版正文"。标题 + 正文 + 结尾互动问题 + 3个判断框架。正文用自然段落，每 300-500 字设观点性小标题。不要出现审查意见、自检清单、来源链接列表。

<<<REVISION_NOTES>>>
这里放审查与修订意见，说明从初稿到终版主要修了什么，以及哪些平台合规风险被排查了。

<<<PRE_PUBLISH_CHECKLIST>>>
这里放发布前自检清单，包含：事实准确性、时效性、来源数量、平台合规检查结果、需要作者亲自确认的点。

可用来源附录：
{source_appendix}
"""
    response = client.chat.completions.create(
        model=config.MODEL,
        messages=[
            {"role": "system", "content": "你是严谨的中文事实核验编辑，重视时效、来源、平台合规和今日头条内容质量。"},
            {"role": "user", "content": review_prompt},
        ],
        temperature=0.2,
        max_tokens=6000,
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


def _resolve_account(account: str) -> dict:
    accts = getattr(config, "ACCOUNTS", {})
    if account in accts:
        return accts[account]
    for name, cfg in accts.items():
        if cfg.get("system_prompt_key") == account:
            return cfg
    return next(iter(accts.values()))


def generate_article_bundle(items: List[Dict], account: str = "科技商业") -> Dict[str, str]:
    if not config.API_KEY:
        raise RuntimeError("未配置 API_KEY，请先在可视化程序中保存 API Key。")

    acct_cfg = _resolve_account(account)
    system_key = acct_cfg.get("system_prompt_key", "tech_biz")
    enable_review = acct_cfg.get("enable_review", True)
    max_age = acct_cfg.get("max_age_hours", 36)

    sys_prompt = SYSTEM_PROMPTS.get(system_key, TECH_BIZ_SYSTEM_PROMPT)

    current_items = sort_by_relevance(filter_current_items(items, max_age_hours=max_age))
    if not current_items:
        raise RuntimeError('没有抓取到有效信息，已阻止生成稿件。')

    client = OpenAI(api_key=config.API_KEY, base_url=config.BASE_URL)
    user_msg = build_messages(current_items, system_key)
    response = client.chat.completions.create(
        model=config.MODEL,
        messages=[
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.75,
        max_tokens=5000,
    )
    draft = response.choices[0].message.content
    logger.info(f"LLM 初稿生成完成，长度 {len(draft)} 字")

    if enable_review:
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
        legacy = getattr(config, "LEGACY_SESSION_MAP", {}).get(topic_label, {})
        account = legacy.get("account", "科技商业")
        bundle = generate_article_bundle(items, account)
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

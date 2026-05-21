"""
节点：generate_cards
职责：根据当前意图草稿和缺失维度，生成 **可选择的选项卡片** 供用户点击。
关键原则：卡片是用户可以直接点的选项，不是问题。每张卡片是一个具体的、可操作的方案。
"""
import json
import re
import uuid
from typing import List, Optional
from langchain_core.messages import HumanMessage, SystemMessage
from app.graph.state import IntentionExtractorState
from app.schemas.intent import IntentCard, ClarifyPhase, StandardizedIntent
from app.llm.factory import create_llm
from app.llm.utils import extract_text


PHASE_QUESTIONS = {
    ClarifyPhase.P1_GOAL: "您最终想完成的具体任务是什么？",
    ClarifyPhase.P2_CRITERIA: "怎样才算完成了这个任务？有哪些可以衡量的标准？",
    ClarifyPhase.P3_CONSTRAINTS: "有什么限制条件需要特别注意的吗？（比如时间、预算、技术要求等）",
    ClarifyPhase.P4_CONTEXT: "还有什么背景信息可以帮助我更好地理解您的任务？",
    ClarifyPhase.P5_PREFERENCES: "您希望最终输出是什么形式？有什么风格或格式偏好吗？",
}

CARD_SYSTEM_PROMPT = """你是一个任务分析专家。你的任务是根据用户已有的描述，生成3个**可以直接点击选择**的选项卡片。

关键原则：卡片必须是用户可以直接选的具体方案/答案，绝对不能是问题！

示例（用户说"帮我调研Agent开发现状"）：
✅ 好：{"title": "📝 Agent全景技术报告", "desc": "系统梳理记忆管理、多Agent调度、工具调用等各模块的技术原理和现状"}
✅ 好：{"title": "📊 主流框架横向对比", "desc": "对比LangChain/CrewAI/AutoGen等框架的架构、优缺点和适用场景"}
✅ 好：{"title": "🗺️ 模块化学习路径", "desc": "按由浅入深顺序规划各模块的学习路线，包含推荐资源"}
❌ 差：{"title": "怎样才算完成？", "desc": "定义成功标准"} ← 这是问题，不是选项！
❌ 差：{"title": "时间限制", "desc": "有没有截止日期？"} ← 这是问题，不是选项！

要求：
1. 生成3个具体的、可操作的选项，每张卡片是一个用户可以直接选的方案
2. 卡片要贴合用户的具体任务场景，基于已有信息推断
3. 选项之间有明显区别，覆盖不同方向
4. 每张卡片标题 ≤20 字，描述 ≤60 字
5. **绝对不能**与已展示过的卡片重复或相似

只返回 JSON 数组：
[{"title": "...", "desc": "...", "match_fields": ["..."]}]"""


async def generate_cards_node(state: IntentionExtractorState) -> dict:
    """
    节点：为当前缺失的维度生成 **可选择** 的选项卡片。
    卡片是具体的选项/方案，用户可以直接点击选择，而不是回答问题。
    会自动跳过之前已展示过的卡片，避免重复。
    """
    phase = state.get("current_phase", ClarifyPhase.P1_GOAL)
    draft: StandardizedIntent = state.get("draft_intent", StandardizedIntent())
    llm_cfg = state.get("llm_config")
    llm = _get_llm(llm_cfg)

    # 收集历史已展示的卡片标题（用于去重）
    prev_titles: List[str] = list(state.get("shown_card_titles", []))

    # 构造上下文供 LLM 参考
    context_desc = _build_context_desc(draft)
    missing_desc = _build_missing_desc(draft)

    # 告诉 LLM 当前最缺什么，让它围绕这个维度生成选项
    target_dimension = _get_target_dimension(draft, phase)

    # 构造去重提示
    dedup_hint = ""
    if prev_titles:
        titles_str = "、".join(prev_titles)
        dedup_hint = f"\n\n以下卡片已经展示过，绝对不能重复或相似：{titles_str}"

    messages = [
        SystemMessage(content=CARD_SYSTEM_PROMPT),
        HumanMessage(
            content=(
                f"用户的任务：{context_desc}\n"
                f"当前最需要补充的维度：{target_dimension}\n"
                f"整体缺失：{missing_desc}"
                f"{dedup_hint}\n\n"
                f"请围绕「{target_dimension}」生成3个具体的可选方案。"
            )
        ),
    ]

    result = await llm.ainvoke(messages)
    raw_cards = _parse_cards(extract_text(result.content))

    # 过滤掉与已展示卡片标题相似的卡片
    cards = []
    for c in raw_cards:
        title = c.get("title", "").strip()
        desc = c.get("desc", "").strip()
        if not title or not desc:
            continue
        if _is_similar_to_any(title, prev_titles):
            continue
        cards.append(IntentCard(
            id=str(uuid.uuid4()),
            title=title,
            desc=desc,
            match_fields=c.get("match_fields", []),
        ))

    # 兜底：LLM 返回不足 3 张时，基于已有目标生成针对性备选卡片
    if len(cards) < 3:
        cards.extend(_build_fallback_cards(draft, phase, count=3 - len(cards), exclude_titles=prev_titles))

    question = PHASE_QUESTIONS.get(phase, "请提供更多信息")

    # 记录本轮展示的卡片标题
    new_titles = [c.title for c in cards]
    all_shown_titles = prev_titles + new_titles

    return {
        "current_cards": cards,
        "current_question": question,
        "shown_card_titles": all_shown_titles,
    }


def _get_target_dimension(draft: StandardizedIntent, phase: ClarifyPhase) -> str:
    """确定当前最需要补充的维度描述"""
    if not draft.top_goal:
        return "核心目标 — 用户想完成什么"
    if len(draft.success_criteria) < 2:
        return "成功标准 — 最终交付物是什么形式、包含哪些内容"
    if not draft.constraints:
        return "约束条件 — 时间、预算等限制"
    if not draft.context:
        return "背景信息 — 用户的技术基础和相关经验"
    if not draft.user_preferences.report_format:
        return "输出偏好 — 报告格式、风格等"
    return PHASE_QUESTIONS.get(phase, "其他补充信息")


def _build_context_desc(draft: StandardizedIntent) -> str:
    """将已知草稿信息整理为给 LLM 的上下文描述"""
    lines = []
    if draft.top_goal:
        lines.append(f"目标：{draft.top_goal}")
    if draft.success_criteria:
        criteria = "；".join([c.criterion for c in draft.success_criteria])
        lines.append(f"成功标准：{criteria}")
    if draft.constraints:
        lines.append(f"约束：{'、'.join(draft.constraints)}")
    if draft.context:
        lines.append(f"背景：{draft.context}")
    return "\n".join(lines) if lines else "（用户刚开始描述）"


def _build_missing_desc(draft: StandardizedIntent) -> str:
    """列出还缺失的维度"""
    missing = []
    if not draft.top_goal:
        missing.append("目标")
    if len(draft.success_criteria) < 2:
        missing.append(f"成功标准（当前{len(draft.success_criteria)}条）")
    if not draft.constraints:
        missing.append("约束条件")
    if not draft.context:
        missing.append("背景信息")
    if not draft.user_preferences.report_format:
        missing.append("输出偏好")
    return "、".join(missing) if missing else "无（信息已充分）"


def _is_similar_to_any(title: str, prev_titles: List[str]) -> bool:
    """检查卡片标题是否与已展示过的标题相似（去掉 emoji 后比较核心词）"""
    import re as _re
    # 去掉 emoji 和空格
    clean = _re.sub(r'[^\w\u4e00-\u9fff]', '', title)
    for pt in prev_titles:
        clean_pt = _re.sub(r'[^\w\u4e00-\u9fff]', '', pt)
        # 完全相同 或 包含关系
        if clean == clean_pt or clean in clean_pt or clean_pt in clean:
            return True
    return False


def _build_fallback_cards(
    draft: StandardizedIntent,
    phase: ClarifyPhase,
    count: int,
    exclude_titles: Optional[List[str]] = None,
) -> list:
    """
    兜底卡片：基于用户已知的 top_goal 和当前阶段生成具体的可选方案。
    绝对不能生成问题式卡片，必须是用户可以直接点的选项。
    会自动跳过已展示过的卡片。
    """
    goal = draft.top_goal or "任务"
    exclude = set(exclude_titles or [])

    # 按阶段生成不同的备选方案池
    phase_pool = {
        ClarifyPhase.P1_GOAL: [
            ("📝 详细技术文档", f"系统梳理{goal}相关的技术原理、实现方案和最佳实践"),
            ("📊 横向对比分析", f"对比{goal}相关的主流方案/框架/工具的优缺点"),
            ("🗺️ 结构化学习路径", f"按由浅入深的顺序规划{goal}的学习路线和关键节点"),
            ("💡 快速入门指南", f"提炼{goal}的核心概念和快速上手步骤"),
            ("🔍 深度调研报告", f"全面调研{goal}的现状、趋势和关键挑战"),
        ],
        ClarifyPhase.P2_CRITERIA: [
            ("📋 交付物清单", f"明确定义{goal}的最终交付物列表和验收标准"),
            ("🎯 量化评估指标", f"为{goal}设定可量化的完成标准和KPI"),
            ("✅ 多维度检查表", f"从完整性、准确性、实用性等维度定义{goal}的验收标准"),
            ("📏 质量基准线", f"设定{goal}的最低质量要求和理想目标"),
        ],
        ClarifyPhase.P3_CONSTRAINTS: [
            ("⏰ 一周内快速交付", f"在时间有限的情况下，优先完成{goal}的核心部分"),
            ("💰 零成本方案", f"使用免费工具和开源资源完成{goal}"),
            ("🔧 技术栈限定", f"基于现有技术栈完成{goal}，不引入新框架"),
            ("📌 最小可行范围", f"聚焦{goal}的最核心需求，先出MVP"),
        ],
        ClarifyPhase.P4_CONTEXT: [
            ("🎓 初学者视角", f"假设没有相关基础，从零开始规划{goal}"),
            ("⚡ 有经验加速", f"基于已有基础，快速推进{goal}的深入部分"),
            ("🔄 从其他领域迁移", f"将其他领域的经验应用到{goal}中"),
        ],
        ClarifyPhase.P5_PREFERENCES: [
            ("📄 Markdown文档", f"以结构化的Markdown格式输出{goal}的结果"),
            ("📊 可视化图表", f"结合图表、架构图等方式展示{goal}的成果"),
            ("📑 PPT演示", f"以演示文稿的形式呈现{goal}的关键发现"),
            ("📝 博客文章", f"以技术博客的写作风格输出{goal}的内容"),
        ],
    }

    # 通用备选池（兜底用）
    generic_pool = [
        ("📋 实践案例合集", f"整理{goal}的典型应用场景和实战案例分析"),
        ("🏗️ 架构设计方案", f"设计{goal}的整体技术架构和模块划分"),
        ("📖 知识体系总结", f"构建{goal}的完整知识图谱和核心要点"),
    ]

    # 优先使用阶段特定卡片
    pool = phase_pool.get(phase, phase_pool[ClarifyPhase.P1_GOAL]) + generic_pool

    result = []
    for title, desc in pool:
        if count <= 0:
            break
        # 跳过已展示过的卡片
        if title in exclude or _is_similar_to_any(title, list(exclude)):
            continue
        result.append(IntentCard(
            id=str(uuid.uuid4()),
            title=title,
            desc=desc,
            match_fields=[],
        ))
        count -= 1

    return result


def _parse_cards(text: str) -> list:
    """从 LLM 输出中解析卡片 JSON 数组，多策略鲁棒解析"""
    if not text or not text.strip():
        return []
    # 策略1：直接解析
    try:
        result = json.loads(text.strip())
        if isinstance(result, list):
            return result
    except (json.JSONDecodeError, ValueError):
        pass
    # 策略2：去掉代码块
    cleaned = text.strip()
    cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned)
    cleaned = re.sub(r'\s*```$', '', cleaned)
    try:
        result = json.loads(cleaned.strip())
        if isinstance(result, list):
            return result
    except (json.JSONDecodeError, ValueError):
        pass
    # 策略3：括号匹配找数组
    start = cleaned.find("[")
    if start >= 0:
        depth = 0
        for i in range(start, len(cleaned)):
            if cleaned[i] in ("[", "{"):
                depth += 1
            elif cleaned[i] in ("]", "}"):
                depth -= 1
                if depth == 0 and cleaned[i] == "]":
                    try:
                        return json.loads(cleaned[start:i+1])
                    except (json.JSONDecodeError, ValueError):
                        break
    return []


def _get_llm(llm_cfg):
    if llm_cfg:
        return create_llm(
            provider=llm_cfg.provider,
            model=llm_cfg.model,
            api_key=llm_cfg.api_key,
            base_url=llm_cfg.base_url,
            temperature=0.8,
        )
    from app.config import settings
    return create_llm(
        provider=settings.LLM_PROVIDER,
        model=settings.LLM_MODEL,
        api_key=settings.OPENAI_API_KEY,
        base_url=settings.OPENAI_BASE_URL,
        temperature=0.8,
    )

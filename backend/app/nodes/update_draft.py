"""
节点：update_draft
职责：根据用户的选卡或自定义输入，将新信息合并到意图草稿中。
关键改进：跨阶段提取 —— 用户一段话可能同时包含目标、标准、约束、背景、偏好，
         全部一次性提取合并，而不是只处理当前阶段。
"""
import json
import re
from copy import deepcopy
from langchain_core.messages import HumanMessage, SystemMessage
from app.graph.state import IntentionExtractorState
from app.schemas.intent import (
    ClarifyPhase, IntentCard, ClarificationEntry,
    SuccessCriterion, UserPreferences, StandardizedIntent,
)
from app.llm.factory import create_llm
from app.llm.utils import extract_text


EXTRACT_SYSTEM_PROMPT = """你是一个结构化信息提取助手。你的任务是从用户的一句话中，尽可能多地提取出以下维度的信息。

重要原则：要积极推断，不要保守。用户说“帮我调研”，这就是目标；“写一份报告”就是成功标准+偏好；“基于LLM”就是背景。把每一句话的含义都分析出来。

特别重要：当用户提到多个具体要求时（如“技术文档”“横向对比”“学习路径”），要把每个要求作为独立的一条成功标准提取，不要合并成一条！

需要提取的维度：
1. top_goal（顶层目标）：用户想要完成什么。例：“帮我调研agent现状” → top_goal: "调研Agent开发现状"
2. success_criteria（成功标准）：如何判断任务完成、期望的输出物。
   - 每个具体要求都是独立的标准！例：“技术文档+横向对比+学习路径” → success_criteria: [{criterion: "输出详细技术文档，梳理技术原理和实现方案"}, {criterion: "进行横向对比分析，对比主流方案优缺点"}, {criterion: "规划结构化学习路径"}]
   - 用户提到“模块”“内容范围”“如XX、YY、ZZ” → 每个模块/内容也是一条标准或补充到已有标准中
3. constraints（约束条件）：时间、预算、技术等限制。
   例：“一周内” → constraints: ["一周内完成"]
   **关键规则**：用户明确表示没有限制时，必须提取 constraints: ["无特殊约束"]！
   以下表达都必须识别为“无约束”：
   - “没什么要求” “没什么限制” “没什么约束”
   - “没有要求” “没有限制” “没有什么要求”
   - “不需要限制” “不用管约束” “无约束”
   - “只是学习” “只是调研” “只是了解一下”
   - “随意” “都可以” “不限制”
   - “没有时间要求” “没有预算限制” “没有技术要求”
   判断标准：只要用户表达的意思是“不需要特别约束/限制”，就要提取。
4. context（背景信息）：用户的技术背景、上下文、前置条件、具体关注的内容范围。
   - 用户提到的“如记忆管理、多agent调度、harness” → context 应记录这些具体模块
   - 用户提到“对比不同渠道内容” → context 也应记录
   - 用户提到“有过XX基础” “有XX经验” → 也应记录到 context
5. user_preferences（偏好）：输出格式、风格。例：“报告” “对比” → preferences: {report_format: "对比报告"}

返回 JSON：
{
  "top_goal": "..." ,
  "success_criteria": [{"criterion": "..."}],
  "constraints": ["..."],
  "context": "...",
  "user_preferences": {"report_format": "...", "tone": "..."}
}
只返回用户信息能推断出的字段。如果某个维度无法从用户输入中推断，就不包含该字段。
只返回 JSON，不要其他内容。"""


async def update_draft_node(state: IntentionExtractorState) -> dict:
    """
    节点：将本轮用户输入（卡片选择或自定义输入）合并到意图草稿中。
    跨阶段提取：无论当前在哪个阶段，都会尝试提取用户提到的所有维度信息。
    """
    draft = deepcopy(state.get("draft_intent", StandardizedIntent()))
    phase = state.get("current_phase", ClarifyPhase.P1_GOAL)
    selected_card_id = state.get("selected_card_id")
    user_input = state.get("raw_user_input", "").strip()
    current_cards = state.get("current_cards", [])
    round_count = state.get("round_count", 0) + 1

    # ── 确定本轮实际内容 ──────────────────────────────────────────
    entry_type = "custom_input"
    effective_text = user_input

    if selected_card_id:
        # 用户选了某张卡片 → 找到卡片内容作为输入
        card = next((c for c in current_cards if c.id == selected_card_id), None)
        if card:
            # 组合卡片标题+描述+匹配字段，让提取更充分
            match_info = ""
            if card.match_fields:
                match_info = f"，涉及维度：{'、'.join(card.match_fields)}"
            effective_text = f"用户选择了方案【{card.title}】：{card.desc}{match_info}"
            entry_type = "card_select"

    # ── 构造已有草稿上下文，让 LLM 了解已有什么 ──────────────────
    existing_context = _build_existing_summary(draft)

    # ── 调用 LLM 提取所有维度的结构化字段 ──────────────────────────
    llm_cfg = state.get("llm_config")
    llm = _get_llm(llm_cfg)

    messages = [
        SystemMessage(content=EXTRACT_SYSTEM_PROMPT),
        HumanMessage(content=(
            f"用户输入：{effective_text}\n\n"
            f"已收集的信息（供参考，避免重复）：\n{existing_context}"
        )),
    ]
    result = await llm.ainvoke(messages)
    raw_text = extract_text(result.content)
    extracted = _parse_extracted(raw_text)

    # 调试日志：检查提取结果
    import logging
    logger = logging.getLogger("update_draft")
    logger.info(f"[update_draft] 用户输入: {effective_text[:80]}")
    logger.info(f"[update_draft] LLM提取结果: {extracted}")

    # ── 兜底：LLM 提取失败时，用规则提取基本信息 ─────────────────
    if not extracted:
        extracted = _rule_based_extract(effective_text)
        logger.info(f"[update_draft] 规则提取兜底结果: {extracted}")

    # ── 将提取结果合并到草稿（跨阶段） ────────────────────────────
    draft = _merge_all_into_draft(draft, extracted)
    draft.round_count = round_count

    # ── 记录澄清日志 ──────────────────────────────────────────────
    log_entry = ClarificationEntry(
        round=round_count,
        phase=phase,
        type=entry_type,
        value=effective_text,
        confirmed=False,
    )
    draft.clarification_log.append(log_entry)

    return {
        "draft_intent": draft,
        "round_count": round_count,
    }


def _build_existing_summary(draft: StandardizedIntent) -> str:
    """构造已收集信息的摘要，供 LLM 参考避免重复提取"""
    parts = []
    if draft.top_goal:
        parts.append(f"顶层目标：{draft.top_goal}")
    if draft.success_criteria:
        criteria = "；".join([c.criterion for c in draft.success_criteria])
        parts.append(f"成功标准：{criteria}")
    if draft.constraints:
        parts.append(f"约束条件：{'；'.join(draft.constraints)}")
    if draft.context:
        parts.append(f"背景信息：{draft.context}")
    if draft.user_preferences.report_format or draft.user_preferences.tone:
        prefs = []
        if draft.user_preferences.report_format:
            prefs.append(f"格式={draft.user_preferences.report_format}")
        if draft.user_preferences.tone:
            prefs.append(f"风格={draft.user_preferences.tone}")
        parts.append(f"偏好：{', '.join(prefs)}")
    return "\n".join(parts) if parts else "（尚无已收集信息）"


def _parse_extracted(text: str) -> dict:
    """从 LLM 输出中解析结构化数据，多种策略确保鲁棒性"""
    import logging
    logger = logging.getLogger("update_draft")
    logger.info(f"[update_draft] LLM原始返回: {text[:200]}")

    if not text or not text.strip():
        logger.warning("[update_draft] LLM返回为空")
        return {}

    # 策略1：直接解析全文
    try:
        result = json.loads(text.strip())
        if isinstance(result, dict):
            logger.info(f"[update_draft] 直接解析成功: {list(result.keys())}")
            return result
    except (json.JSONDecodeError, ValueError):
        pass

    # 策略2：去掉 markdown 代码块标记
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned)
        cleaned = re.sub(r'\s*```$', '', cleaned)
        try:
            result = json.loads(cleaned.strip())
            if isinstance(result, dict):
                logger.info(f"[update_draft] 去掉代码块后解析成功: {list(result.keys())}")
                return result
        except (json.JSONDecodeError, ValueError):
            pass

    # 策略3：提取第一个 JSON 对象
    try:
        # 找到第一个 { 和配对的 }
        start = cleaned.find("{")
        if start >= 0:
            # 逐层匹配括号
            depth = 0
            for i in range(start, len(cleaned)):
                if cleaned[i] == "{":
                    depth += 1
                elif cleaned[i] == "}":
                    depth -= 1
                    if depth == 0:
                        json_str = cleaned[start:i+1]
                        result = json.loads(json_str)
                        if isinstance(result, dict):
                            logger.info(f"[update_draft] 括号匹配解析成功: {list(result.keys())}")
                            return result
                        break
    except (json.JSONDecodeError, ValueError) as e:
        logger.warning(f"[update_draft] JSON解析失败: {e}")

    logger.warning(f"[update_draft] 所有解析策略均失败")
    return {}


def _merge_all_into_draft(draft: StandardizedIntent, extracted: dict) -> StandardizedIntent:
    """
    将提取的所有维度字段合并到草稿中（跨阶段）。
    只要用户提到了某个维度的信息，就立即更新。
    """
    # 顶层目标
    if goal := extracted.get("top_goal"):
        draft.top_goal = goal

    # 成功标准（追加，不覆盖已有的）
    criteria_raw = extracted.get("success_criteria", [])
    for c in criteria_raw:
        if isinstance(c, dict):
            criterion_text = c.get("criterion", "")
            # 去重：不重复添加相同的标准
            if criterion_text and not any(
                sc.criterion == criterion_text for sc in draft.success_criteria
            ):
                draft.success_criteria.append(
                    SuccessCriterion(
                        criterion=criterion_text,
                        validation=c.get("validation", ""),
                    )
                )

    # 约束条件（追加，去重）
    constraints = extracted.get("constraints", [])
    for c in constraints:
        if isinstance(c, str) and c and c not in draft.constraints:
            draft.constraints.append(c)

    # 背景信息（追加/合并）
    if ctx := extracted.get("context"):
        if draft.context:
            draft.context = f"{draft.context}\n{ctx}"
        else:
            draft.context = ctx

    # 偏好
    prefs = extracted.get("user_preferences", {})
    if isinstance(prefs, dict):
        if fmt := prefs.get("report_format"):
            draft.user_preferences.report_format = fmt
        if tone := prefs.get("tone"):
            draft.user_preferences.tone = tone
        if lang := prefs.get("language"):
            draft.user_preferences.language = lang

    return draft


def _get_llm(llm_cfg):
    if llm_cfg:
        return create_llm(
            provider=llm_cfg.provider,
            model=llm_cfg.model,
            api_key=llm_cfg.api_key,
            base_url=llm_cfg.base_url,
            temperature=0.3,
        )
    from app.config import settings
    return create_llm(
        provider=settings.LLM_PROVIDER,
        model=settings.LLM_MODEL,
        api_key=settings.OPENAI_API_KEY,
        base_url=settings.OPENAI_BASE_URL,
        temperature=0.3,
    )


def _rule_based_extract(text: str) -> dict:
    """
    规则兜底提取：当 LLM JSON 提取失败时，用正则和关键词提取基本信息。
    确保即使用户输入没有被 LLM 正确解析，也能提取到最基本的目标和标准。
    """
    if not text or not text.strip():
        return {}

    result = {}
    text = text.strip()

    # 提取顶层目标 —— 寻找"调研""帮我""想""需要"等关键词后的内容
    goal_patterns = [
        r'(?:帮我|需要|想要|想|请)(?:帮你)?(?:深入)?(?:调研|了解|学习|分析|整理|研究)(.+?)(?:的|相关|$)',
        r'(?:关于|对于)(.+?)(?:的|相关|现状|现状|内容|$)',
    ]
    for pat in goal_patterns:
        m = re.search(pat, text)
        if m and m.group(1).strip():
            goal_text = m.group(1).strip()
            if len(goal_text) > 3:
                result["top_goal"] = f"调研{goal_text}"
                break

    # 提取成功标准 —— 按常见分隔符拆分（📝📊🗺️💡🔍 等emoji、数字序号）
    criteria = []
    # 按 emoji 分割
    parts = re.split(r'[📝📊🗺️💡🔍📋🏗️📖🎯✅🚫🎨⚡🔧💰⏰📌📄📑🎓🔄]+', text)
    for part in parts:
        part = part.strip()
        if not part or len(part) < 4:
            continue
        # 过滤掉太短的、不含实际内容的
        if any(kw in part for kw in ['系统梳理', '对比', '规划', '整理', '分析', '设计',
                                       '构建', '提炼', '输出', '调研', '学习', '对比']):
            # 清理：取第一句（到句号/分号为止）
            clean = re.split(r'[。\n；]', part)[0].strip()
            if clean and len(clean) >= 4:
                criteria.append({"criterion": clean})

    if criteria:
        result["success_criteria"] = criteria

    # 提取背景信息 —— "如XX、YY、ZZ"模式
    context_parts = []
    like_match = re.search(r'如(.+?)等', text)
    if like_match:
        context_parts.append(f"具体关注模块：{like_match.group(1)}等")

    # 提取"XX、YY、ZZ"列举模式（至少3个并列项）
    list_match = re.search(r'[:：]?\s*([\u4e00-\u9fff]+(?:[、,，]\s*[\u4e00-\u9fff]+){2,})', text)
    if list_match and not context_parts:
        context_parts.append(f"关注内容：{list_match.group(1)}")

    if context_parts:
        result["context"] = "；".join(context_parts)

    # 提取约束条件 —— “没有限制”“无约束”“没什么要求”等 → 记录为“无特殊约束”
    no_constraint_patterns = [
        r'没[有什么]?.{0,4}(?:限制|约束|要求|条件)',
        r'没有.{0,4}(?:限制|约束|要求|条件)',
        r'(?:无|不)(?:特殊|额外|具体)?(?:约束|限制|要求)',
        r'不限(?:时间|预算|成本)',
        r'只是.{0,6}(?:学习|了解|调研)',
        r'不.{0,2}(?:需要|用)(?:限制|约束|要求)',
    ]
    if any(re.search(pat, text) for pat in no_constraint_patterns):
        result["constraints"] = ["无特殊约束（用户明确表示无限制）"]

    # 提取偏好 —— "报告""文档""对比"等关键词
    if any(kw in text for kw in ['报告', '文档']):
        result["user_preferences"] = {"report_format": "调研报告"}
    if any(kw in text for kw in ['对比', '横向对比', '比较']):
        if "user_preferences" not in result:
            result["user_preferences"] = {}
        result["user_preferences"]["tone"] = "对比分析"

    return result

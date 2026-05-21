/**
 * Pinia Store —— 意图提取器全局状态（SSE 流式版本）
 * 管理会话、消息列表、置信度、卡片等所有前端状态
 * 通过 SSE 逐步接收后端节点执行结果，实时更新 UI
 */
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { createSessionStream, sendMessageStream } from '../api/intent'
import type {
  ChatMessage, IntentCard, SummaryResponse,
  AgentResponse, LLMConfig, IntentState, ConfidenceBreakdown
} from '../types/intent'

const DEFAULT_LLM_CONFIG: LLMConfig = {
  provider: 'openai',
  model: 'gpt-4o',
}

function makeId() {
  return Math.random().toString(36).slice(2)
}

export const useIntentStore = defineStore('intent', () => {
  // ── 会话状态 ──────────────────────────────────────────────────
  const sessionId = ref<string>('')
  const intentState = ref<IntentState>('INIT')
  const currentPhase = ref<string>('P1')
  const confidence = ref<number>(0)
  const confidenceBreakdown = ref<ConfidenceBreakdown>({
    goal_clarity: 0, criteria_spec: 0, constraint_def: 0,
    context_adequ: 0, pref_clear: 0, confirm_signal: 0,
  })
  const isFinalized = ref<boolean>(false)
  const isLoading = ref<boolean>(false)
  const errorMsg = ref<string>('')

  // ── 消息列表 ──────────────────────────────────────────────────
  const messages = ref<ChatMessage[]>([])

  // ── 当前轮次卡片 ──────────────────────────────────────────────
  const currentCards = ref<IntentCard[]>([])
  const currentQuestion = ref<string>('')
  const currentSummary = ref<SummaryResponse | undefined>(undefined)

  // ── LLM 配置（从 ConfigView 写入） ───────────────────────────
  const llmConfig = ref<LLMConfig>({ ...DEFAULT_LLM_CONFIG })

  // ── 计算属性 ──────────────────────────────────────────────────
  const confidencePct = computed(() => Math.round(confidence.value * 100))

  const phaseLabels: Record<string, string> = {
    P1: '🎯 顶层目标',
    P2: '✅ 成功标准',
    P3: '🚫 约束条件',
    P4: '📋 背景信息',
    P5: '🎨 输出偏好',
  }
  const currentPhaseLabel = computed(() => phaseLabels[currentPhase.value] || '')

  // ── 节点中文标签（用于流式展示） ──────────────────────────────
  const nodeLabels: Record<string, string> = {
    detect_intent: '🔍 识别意图',
    update_draft: '📝 更新意图草稿',
    evaluate_confidence: '📊 评估置信度',
    generate_cards: '🃏 生成选项卡片',
    generate_summary: '📋 生成理解摘要',
    finalize_intent: '✅ 锁定意图',
  }

  // ── 当前流式状态指示 ──────────────────────────────────────────
  const streamingNode = ref<string>('')

  // ── Actions ───────────────────────────────────────────────────

  /** 流式回调：节点完成时更新 UI */
  function _onNodeComplete(node: string, data: Record<string, unknown>) {
    streamingNode.value = node

    // 实时更新置信度（evaluate_confidence 节点完成时）
    if (typeof data.confidence === 'number') {
      confidence.value = data.confidence
    }
    if (data.confidence_breakdown && typeof data.confidence_breakdown === 'object') {
      confidenceBreakdown.value = data.confidence_breakdown as ConfidenceBreakdown
    }

    // 实时更新卡片（generate_cards 节点完成时）
    if (data.current_cards) {
      currentCards.value = data.current_cards as IntentCard[]
    }
    if (data.current_question) {
      currentQuestion.value = data.current_question as string
    }

    // 实时更新阶段
    if (data.current_phase) {
      currentPhase.value = data.current_phase as string
    }
    if (data.current_state) {
      intentState.value = data.current_state as IntentState
    }

    // 更新最后一条助手消息的内容（流式追加节点标签）
    const lastMsg = messages.value[messages.value.length - 1]
    if (lastMsg && lastMsg.role === 'assistant') {
      const label = nodeLabels[node] || node
      // 追加节点完成标记（如果还没有）
      if (!lastMsg._completedNodes) {
        lastMsg._completedNodes = []
      }
      if (!lastMsg._completedNodes.includes(node)) {
        lastMsg._completedNodes.push(node)
        lastMsg._nodeLabels = lastMsg._completedNodes
          .map(n => nodeLabels[n] || n)
          .join(' → ')
      }
    }
  }

  /** 流式回调：最终完成时处理完整响应 */
  function _handleAgentResponse(res: AgentResponse) {
    intentState.value = res.state
    const summary = res.summary

    if (summary) {
      confidence.value = summary.confidence
      if (summary.confidence_breakdown) {
        confidenceBreakdown.value = summary.confidence_breakdown
      }
      if (summary.current_phase) {
        currentPhase.value = summary.current_phase
      }
      currentCards.value = summary.cards || []
      currentQuestion.value = summary.question || ''
      currentSummary.value = summary
      isFinalized.value = summary.is_finalized
    }

    // 更新或添加助手消息
    const lastMsg = messages.value[messages.value.length - 1]
    if (lastMsg && lastMsg.role === 'assistant' && !lastMsg.content) {
      // 更新之前创建的占位助手消息
      lastMsg.content = res.message
      lastMsg.cards = summary?.cards
      lastMsg.question = summary?.question
      lastMsg.summary = summary
    } else {
      // 添加新的助手消息
      messages.value.push({
        id: makeId(),
        role: 'assistant',
        content: res.message,
        timestamp: Date.now(),
        cards: summary?.cards,
        question: summary?.question,
        summary,
      })
    }

    streamingNode.value = ''
  }

  /** 发送第一条消息（创建新会话，SSE 流式） */
  async function startConversation(text: string) {
    isLoading.value = true
    errorMsg.value = ''
    messages.value = []
    isFinalized.value = false
    confidence.value = 0

    // 添加用户消息
    messages.value.push({
      id: makeId(), role: 'user', content: text, timestamp: Date.now(),
    })

    // 添加占位助手消息（流式过程中逐步更新）
    messages.value.push({
      id: makeId(), role: 'assistant', content: '', timestamp: Date.now(),
      _completedNodes: [],
      _nodeLabels: '',
    })

    try {
      await createSessionStream(text, llmConfig.value, {
        onStart: (sid: string) => {
          sessionId.value = sid
        },
        onNodeComplete: (node: string, data: Record<string, unknown>) => {
          _onNodeComplete(node, data)
        },
        onComplete: (res: AgentResponse) => {
          _handleAgentResponse(res)
        },
        onError: (msg: string) => {
          errorMsg.value = msg
          // 移除空的占位消息
          const last = messages.value[messages.value.length - 1]
          if (last && last.role === 'assistant' && !last.content) {
            messages.value.pop()
          }
        },
      })
    } catch (e: unknown) {
      errorMsg.value = e instanceof Error ? e.message : '连接后端失败，请检查服务是否启动'
      const last = messages.value[messages.value.length - 1]
      if (last && last.role === 'assistant' && !last.content) {
        messages.value.pop()
      }
    } finally {
      isLoading.value = false
      streamingNode.value = ''
    }
  }

  /** 发送文本消息（继续对话，SSE 流式） */
  async function sendText(text: string) {
    if (!sessionId.value) return
    isLoading.value = true
    errorMsg.value = ''

    messages.value.push({
      id: makeId(), role: 'user', content: text, timestamp: Date.now(),
    })

    // 添加占位助手消息
    messages.value.push({
      id: makeId(), role: 'assistant', content: '', timestamp: Date.now(),
      _completedNodes: [],
      _nodeLabels: '',
    })

    try {
      await sendMessageStream(sessionId.value, text, undefined, {
        onStart: () => {},
        onNodeComplete: (node: string, data: Record<string, unknown>) => {
          _onNodeComplete(node, data)
        },
        onComplete: (res: AgentResponse) => {
          _handleAgentResponse(res)
        },
        onError: (msg: string) => {
          errorMsg.value = msg
          const last = messages.value[messages.value.length - 1]
          if (last && last.role === 'assistant' && !last.content) {
            messages.value.pop()
          }
        },
      })
    } catch (e: unknown) {
      errorMsg.value = e instanceof Error ? e.message : '请求失败'
      const last = messages.value[messages.value.length - 1]
      if (last && last.role === 'assistant' && !last.content) {
        messages.value.pop()
      }
    } finally {
      isLoading.value = false
      streamingNode.value = ''
    }
  }

  /** 用户点击了某张卡片 */
  async function selectCard(card: IntentCard) {
    if (!sessionId.value) return
    isLoading.value = true
    errorMsg.value = ''

    messages.value.push({
      id: makeId(), role: 'user',
      content: `【选择卡片】${card.title}`,
      timestamp: Date.now(),
    })

    // 添加占位助手消息
    messages.value.push({
      id: makeId(), role: 'assistant', content: '', timestamp: Date.now(),
      _completedNodes: [],
      _nodeLabels: '',
    })

    try {
      await sendMessageStream(sessionId.value, card.title, card.id, {
        onStart: () => {},
        onNodeComplete: (node: string, data: Record<string, unknown>) => {
          _onNodeComplete(node, data)
        },
        onComplete: (res: AgentResponse) => {
          _handleAgentResponse(res)
        },
        onError: (msg: string) => {
          errorMsg.value = msg
          const last = messages.value[messages.value.length - 1]
          if (last && last.role === 'assistant' && !last.content) {
            messages.value.pop()
          }
        },
      })
    } catch (e: unknown) {
      errorMsg.value = e instanceof Error ? e.message : '请求失败'
      const last = messages.value[messages.value.length - 1]
      if (last && last.role === 'assistant' && !last.content) {
        messages.value.pop()
      }
    } finally {
      isLoading.value = false
      streamingNode.value = ''
    }
  }

  /** 用户点击"确认无误"按钮 */
  async function confirmSummary() {
    if (!sessionId.value) return
    await sendText('确认，理解无误')
  }

  /** 重置会话 */
  function resetSession() {
    sessionId.value = ''
    intentState.value = 'INIT'
    currentPhase.value = 'P1'
    confidence.value = 0
    isFinalized.value = false
    messages.value = []
    currentCards.value = []
    currentQuestion.value = ''
    currentSummary.value = undefined
    errorMsg.value = ''
    streamingNode.value = ''
  }

  /** 更新 LLM 配置 */
  function setLLMConfig(config: LLMConfig) {
    llmConfig.value = { ...config }
  }

  return {
    // state
    sessionId, intentState, currentPhase, confidence, confidenceBreakdown,
    isFinalized, isLoading, errorMsg, messages, currentCards, currentQuestion,
    currentSummary, llmConfig, streamingNode,
    // computed
    confidencePct, currentPhaseLabel,
    // actions
    startConversation, sendText, selectCard, confirmSummary,
    resetSession, setLLMConfig,
  }
})

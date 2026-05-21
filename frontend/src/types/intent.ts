/**
 * TypeScript 类型定义 —— 与后端 Pydantic 模型对应
 */

export type IntentState =
  | 'INIT'
  | 'CLARIFYING'
  | 'WAIT_CONFIRM'
  | 'MODIFYING'
  | 'CONFIRMED'
  | 'FINALIZED'

export type ClarifyPhase = 'P1' | 'P2' | 'P3' | 'P4' | 'P5'

export interface IntentCard {
  id: string
  title: string
  desc: string
  match_fields: string[]
}

export interface SuccessCriterion {
  criterion: string
  validation: string
}

export interface UserPreferences {
  report_format?: string
  tone?: string
  language?: string
  extra?: Record<string, unknown>
}

export interface ConfidenceBreakdown {
  goal_clarity: number
  criteria_spec: number
  constraint_def: number
  context_adequ: number
  pref_clear: number
  confirm_signal: number
}

export interface StandardizedIntent {
  intent_id: string
  top_goal: string
  success_criteria: SuccessCriterion[]
  constraints: string[]
  context: string
  user_preferences: UserPreferences
  confidence: number
  confidence_breakdown: ConfidenceBreakdown
  state: IntentState
  created_at: string
}

export interface SummaryResponse {
  summary_text: string
  confidence: number
  confidence_breakdown: ConfidenceBreakdown
  state: IntentState
  current_phase?: ClarifyPhase
  cards?: IntentCard[]
  question?: string
  is_finalized: boolean
  final_intent?: StandardizedIntent
}

export interface AgentResponse {
  session_id: string
  message: string
  summary?: SummaryResponse
  state: IntentState
}

export interface LLMConfig {
  provider: 'openai' | 'anthropic'
  model: string
  api_key?: string
  base_url?: string
}

// 聊天消息（前端展示用）
export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: number
  cards?: IntentCard[]
  question?: string
  summary?: SummaryResponse
  // 流式状态（内部使用）
  _completedNodes?: string[]
  _nodeLabels?: string
}

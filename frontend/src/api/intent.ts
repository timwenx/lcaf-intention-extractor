/**
 * API 请求封装 —— 与后端 FastAPI 对接（SSE 流式版本）
 */
import type { AgentResponse, LLMConfig, StandardizedIntent, IntentCard, SummaryResponse, ConfidenceBreakdown, IntentState, ClarifyPhase } from '../types/intent'

const BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

/** SSE 事件类型 */
export interface SSEStartEvent { type: 'start'; session_id: string }
export interface SSENodeEvent { type: 'node_complete'; node: string; data: Record<string, unknown> }
export interface SSECompleteEvent { type: 'complete'; response: AgentResponse }
export interface SSEErrorEvent { type: 'error'; message: string }
export type SSEEvent = SSEStartEvent | SSENodeEvent | SSECompleteEvent | SSEErrorEvent

/** SSE 回调接口 */
export interface SSECallbacks {
  onStart?: (sessionId: string) => void
  onNodeComplete?: (node: string, data: Record<string, unknown>) => void
  onComplete?: (response: AgentResponse) => void
  onError?: (message: string) => void
}

/**
 * 通用 SSE 流式请求函数。
 * 后端返回的 SSE 格式为：每行 `data: {...}\n\n`
 * 解析每个 data JSON 后根据 type 分发回调。
 */
async function fetchSSE(url: string, body: unknown, callbacks: SSECallbacks): Promise<void> {
  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

  if (!response.ok) {
    const errText = await response.text()
    callbacks.onError?.(`请求失败 (${response.status}): ${errText}`)
    return
  }

  const reader = response.body?.getReader()
  if (!reader) {
    callbacks.onError?.('无法获取响应流')
    return
  }

  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })

    // 按行解析 SSE data
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''  // 保留未完成的行

    for (const line of lines) {
      const trimmed = line.trim()
      if (!trimmed.startsWith('data:')) continue

      const jsonStr = trimmed.slice(5).trim()
      if (!jsonStr) continue

      try {
        const event: SSEEvent = JSON.parse(jsonStr)

        switch (event.type) {
          case 'start':
            callbacks.onStart?.(event.session_id)
            break
          case 'node_complete':
            callbacks.onNodeComplete?.(event.node, event.data)
            break
          case 'complete':
            callbacks.onComplete?.(event.response)
            break
          case 'error':
            callbacks.onError?.(event.message)
            break
        }
      } catch {
        // 忽略非 JSON 行
      }
    }
  }
}

/** 创建新会话（SSE 流式） */
export function createSessionStream(
  initialMessage: string,
  llmConfig: LLMConfig | undefined,
  callbacks: SSECallbacks
): Promise<void> {
  return fetchSSE(`${BASE_URL}/api/intent/sessions`, {
    initial_message: initialMessage,
    llm_config: llmConfig,
  }, callbacks)
}

/** 在已有会话中发送消息（SSE 流式） */
export function sendMessageStream(
  sessionId: string,
  message: string,
  selectedCardId: string | undefined,
  callbacks: SSECallbacks
): Promise<void> {
  return fetchSSE(`${BASE_URL}/api/intent/sessions/${sessionId}/messages`, {
    session_id: sessionId,
    message,
    selected_card_id: selectedCardId,
  }, callbacks)
}

/** 获取当前意图草稿 */
export async function getIntent(sessionId: string): Promise<StandardizedIntent> {
  const response = await fetch(`${BASE_URL}/api/intent/sessions/${sessionId}/intent`)
  const data = await response.json()
  return data
}

/** 更新 LLM 配置（全局默认，持久化到 DB） */
export async function updateLLMConfig(config: LLMConfig): Promise<void> {
  await fetch(`${BASE_URL}/api/intent/config/llm`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  })
}

/** 读取已保存的 LLM 配置 */
export async function getLLMConfig(): Promise<LLMConfig | null> {
  try {
    const response = await fetch(`${BASE_URL}/api/intent/config/llm`)
    return await response.json()
  } catch {
    return null
  }
}

/** 健康检查 */
export async function healthCheck(): Promise<boolean> {
  try {
    await fetch(`${BASE_URL}/health`)
    return true
  } catch {
    return false
  }
}

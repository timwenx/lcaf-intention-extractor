<script setup lang="ts">
/**
 * ChatView —— 主聊天界面
 * 实现方案第 7 章 UX 原型：卡片选择、理解摘要确认、置信度进度条
 */
import { ref, nextTick, computed, onMounted } from 'vue'
import { marked } from 'marked'
import {
  NInput, NButton, NSpin, NAlert
} from 'naive-ui'
import IntentCard from '../components/IntentCard.vue'
import UnderstandingSummary from '../components/UnderstandingSummary.vue'
import { useIntentStore } from '../stores/intentStore'
import { getLLMConfig } from '../api/intent'
import type { IntentCard as IIntentCard } from '../types/intent'

const store = useIntentStore()
const inputText = ref('')
const customOpen = ref(false)
const customText = ref('')
const chatScrollRef = ref<HTMLElement>()

// 节点中文标签（与 store 保持一致）
const nodeLabels: Record<string, string> = {
  detect_intent: '🔍 识别意图',
  update_draft: '📝 更新意图草稿',
  evaluate_confidence: '📊 评估置信度',
  generate_cards: '🃏 生成选项卡片',
  generate_summary: '📋 生成理解摘要',
  finalize_intent: '✅ 锁定意图',
}

// 每次进入聊天页时，从后端同步最新 LLM 配置到 store
onMounted(async () => {
  const saved = await getLLMConfig()
  if (saved) store.setLLMConfig(saved)
})

const canSend = computed(() =>
  !store.isLoading && !store.isFinalized && !!store.sessionId
)

function renderMarkdown(text: string): string {
  return marked.parse(text) as string
}

async function scrollToBottom() {
  await nextTick()
  if (chatScrollRef.value) {
    chatScrollRef.value.scrollTop = chatScrollRef.value.scrollHeight
  }
}

async function handleStart() {
  if (!inputText.value.trim()) return
  const text = inputText.value.trim()
  inputText.value = ''
  await store.startConversation(text)
  await scrollToBottom()
}

async function handleSend() {
  if (!inputText.value.trim() || !canSend.value) return
  const text = inputText.value.trim()
  inputText.value = ''
  await store.sendText(text)
  await scrollToBottom()
}

async function handleCardSelect(card: IIntentCard) {
  if (!canSend.value) return
  customOpen.value = false
  await store.selectCard(card)
  await scrollToBottom()
}

async function handleCustomSubmit() {
  if (!customText.value.trim() || !canSend.value) return
  const text = customText.value.trim()
  customText.value = ''
  customOpen.value = false
  await store.sendText(text)
  await scrollToBottom()
}

function handleReset() {
  store.resetSession()
  inputText.value = ''
  customOpen.value = false
}

function onInputKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    if (store.sessionId) {
      handleSend()
    } else {
      handleStart()
    }
  }
}
</script>

<template>
  <div class="chat-layout">
    <!-- 左侧：对话区 -->
    <div class="chat-main">
      <!-- 消息列表 -->
      <div class="chat-messages" ref="chatScrollRef">
        <!-- 空状态 -->
        <div v-if="!store.messages.length" class="empty-state">
          <div class="empty-icon">🤖</div>
          <h2>LCAF 意图提取器</h2>
          <p>请描述您的任务，我将通过多轮对话帮您精确提炼需求。</p>
          <p style="font-size:12px;color:#aaa;margin-top:8px">示例：为公司撰写 2025 年市场进入策略报告</p>
        </div>

        <!-- 消息气泡 -->
        <div
          v-for="msg in store.messages"
          :key="msg.id"
          class="message-wrapper"
          :class="msg.role"
        >
          <div class="avatar">{{ msg.role === 'user' ? '👤' : '🤖' }}</div>
          <div class="bubble-area">
            <!-- 流式进度（占位消息内容为空时，显示进度链代替气泡） -->
            <div
              v-if="msg.role === 'assistant' && !msg.content"
              class="streaming-progress"
            >
              <n-spin size="small" />
              <span class="streaming-text">
                {{ store.streamingNode ? nodeLabels[store.streamingNode] || store.streamingNode : '思考中...' }}
              </span>
              <span v-if="msg._nodeLabels" class="streaming-chain">{{ msg._nodeLabels }}</span>
            </div>

            <!-- 消息正文（内容不为空时显示） -->
            <div
              v-if="msg.content"
              class="bubble"
              :class="msg.role"
              v-html="msg.role === 'assistant' ? renderMarkdown(msg.content) : msg.content"
            />

            <!-- 卡片区域（仅最后一条 assistant 消息显示可交互卡片） -->
            <div
              v-if="msg.role === 'assistant' && msg.cards?.length && msg.id === store.messages.filter(m=>m.role==='assistant').at(-1)?.id"
              class="cards-area"
            >
              <div class="cards-question">{{ msg.question }}</div>
              <div class="cards-row">
                <IntentCard
                  v-for="card in msg.cards"
                  :key="card.id"
                  :card="card"
                  :disabled="store.isLoading || store.isFinalized"
                  @select="handleCardSelect"
                />
              </div>
              <!-- 自定义入口 -->
              <div class="custom-entry">
                <n-button
                  text
                  size="small"
                  @click="customOpen = !customOpen"
                  :disabled="store.isLoading || store.isFinalized"
                >
                  {{ customOpen ? '▲ 收起' : '✏️ 以上都不对，我自定义输入' }}
                </n-button>
                <div v-if="customOpen" class="custom-input-area">
                  <n-input
                    v-model:value="customText"
                    type="textarea"
                    placeholder="请详细描述您的想法..."
                    :autosize="{ minRows: 2, maxRows: 5 }"
                    style="margin-top:8px"
                  />
                  <n-button
                    type="primary"
                    size="small"
                    style="margin-top:8px"
                    :loading="store.isLoading"
                    @click="handleCustomSubmit"
                  >
                    提交自定义描述
                  </n-button>
                </div>
              </div>
            </div>



            <!-- 完成状态 -->
            <div v-if="msg.role === 'assistant' && store.isFinalized && msg.id === store.messages.filter(m=>m.role==='assistant').at(-1)?.id" class="finalized-badge">
              🎉 意图已锁定，任务 ID: {{ msg.summary?.final_intent?.intent_id?.slice(0,8) }}...
            </div>
          </div>
        </div>


      </div>

      <!-- 错误提示 -->
      <n-alert v-if="store.errorMsg" type="error" closable style="margin: 8px 16px" @close="store.errorMsg=''">
        {{ store.errorMsg }}
      </n-alert>

      <!-- 输入区 -->
      <div class="input-area">
        <n-input
          v-model:value="inputText"
          type="textarea"
          :placeholder="store.sessionId ? '继续描述，或直接点击上方卡片选择...' : '请描述您想完成的任务...'"
          :autosize="{ minRows: 1, maxRows: 4 }"
          :disabled="store.isLoading || store.isFinalized"
          @keydown="onInputKeydown"
          style="flex:1"
        />
        <div class="input-buttons">
          <n-button
            v-if="!store.sessionId"
            type="primary"
            :loading="store.isLoading"
            :disabled="!inputText.trim()"
            @click="handleStart"
          >
            开始
          </n-button>
          <n-button
            v-else
            type="primary"
            :loading="store.isLoading"
            :disabled="!inputText.trim() || store.isFinalized"
            @click="handleSend"
          >
            发送
          </n-button>
          <n-button v-if="store.sessionId" @click="handleReset" :disabled="store.isLoading">
            重置
          </n-button>
        </div>
      </div>
    </div>

    <!-- 右侧：置信度面板 -->
    <div class="sidebar" v-if="store.sessionId">
      <UnderstandingSummary
        :confidence="store.confidence"
        :breakdown="store.confidenceBreakdown"
        :current-phase="store.currentPhase"
        :intent-state="store.intentState"
      />
    </div>
  </div>
</template>

<style scoped>
.chat-layout {
  display: flex;
  height: calc(100vh - 56px);
  gap: 0;
}
.chat-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.empty-state {
  display: flex; flex-direction: column; align-items: center;
  justify-content: center; flex: 1; text-align: center;
  color: #aaa; gap: 10px; padding: 60px 0;
}
.empty-icon { font-size: 48px; }
.empty-state h2 { color: #333; font-size: 20px; }
.empty-state p { font-size: 14px; }

.message-wrapper {
  display: flex; align-items: flex-start; gap: 10px;
}
.message-wrapper.user { flex-direction: row-reverse; }
.avatar { font-size: 22px; flex-shrink: 0; margin-top: 4px; }
.bubble-area { display: flex; flex-direction: column; gap: 8px; max-width: 80%; }
.message-wrapper.user .bubble-area { align-items: flex-end; }

.bubble {
  padding: 10px 14px;
  border-radius: 12px;
  font-size: 14px;
  line-height: 1.7;
  word-break: break-word;
}
.bubble.user {
  background: #18a058; color: #fff;
  border-bottom-right-radius: 4px;
}
.bubble.assistant {
  background: #fff; color: #333;
  border: 1px solid #e8e8e8;
  border-bottom-left-radius: 4px;
}
.bubble :deep(p) { margin: 0 0 6px; }
.bubble :deep(p:last-child) { margin-bottom: 0; }
.bubble :deep(strong) { color: #18a058; }
.bubble :deep(code) { background: #f0f0f0; padding: 1px 4px; border-radius: 3px; font-size: 12px; }

.cards-area { display: flex; flex-direction: column; gap: 10px; }
.cards-question { font-size: 13px; font-weight: 600; color: #555; }
.cards-row { display: flex; gap: 10px; flex-wrap: wrap; }
.custom-entry { margin-top: 4px; }
.custom-input-area { display: flex; flex-direction: column; padding-left: 4px; }

.confirm-area { display: flex; gap: 8px; margin-top: 4px; }
.finalized-badge {
  background: #f0f9f3; border: 1px solid #b0e0c0;
  border-radius: 8px; padding: 8px 12px;
  font-size: 13px; color: #18a058; font-weight: 600;
}

.loading-row { display: flex; align-items: center; padding: 8px 0; color: #aaa; }

.streaming-progress {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: #fff;
  border: 1px solid #e8e8e8;
  border-radius: 12px;
  border-bottom-left-radius: 4px;
  min-height: 40px;
}
.streaming-text {
  color: #18a058;
  font-size: 13px;
  font-weight: 500;
}
.streaming-chain {
  color: #aaa;
  font-size: 11px;
  margin-left: 4px;
}

.input-area {
  display: flex; align-items: flex-end; gap: 10px;
  padding: 12px 24px 20px;
  border-top: 1px solid #e8e8e8;
  background: #fff;
}
.input-buttons { display: flex; flex-direction: column; gap: 6px; }

.sidebar {
  width: 280px;
  flex-shrink: 0;
  padding: 16px;
  border-left: 1px solid #e8e8e8;
  overflow-y: auto;
  background: #fafafa;
}

@media (max-width: 768px) {
  .sidebar { display: none; }
  .bubble-area { max-width: 90%; }
  .cards-row { flex-direction: column; }
}
</style>

<script setup lang="ts">
/**
 * ConfigView —— LLM 系统配置页面
 * 支持 OpenAI / Anthropic 切换、模型选择、API Key 和 Base URL 配置
 */
import { ref, watch, onMounted } from 'vue'
import {
  NCard, NForm, NFormItem, NSelect, NInput, NButton,
  NAlert, NSpace, NDivider, NTag
} from 'naive-ui'
import { useIntentStore } from '../stores/intentStore'
import { updateLLMConfig, getLLMConfig, healthCheck } from '../api/intent'
import type { LLMConfig } from '../types/intent'

const store = useIntentStore()

// 本地表单状态（编辑时不直接影响全局配置）
const form = ref<LLMConfig>({ ...store.llmConfig })
const saving = ref(false)
const saveMsg = ref('')
const saveError = ref('')
const backendOk = ref<boolean | null>(null)
const checkingBackend = ref(false)
const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

const providerOptions = [
  { label: 'OpenAI (GPT)', value: 'openai' },
  { label: 'Anthropic (Claude)', value: 'anthropic' },
]

// provider 切换时自动填入对应默认模型名
watch(() => form.value.provider, (p) => {
  form.value.model = p === 'openai' ? 'gpt-4o' : 'claude-3-5-sonnet-20241022'
})

async function saveConfig() {
  saving.value = true
  saveMsg.value = ''
  saveError.value = ''
  try {
    // 更新后端默认配置
    await updateLLMConfig(form.value)
    // 更新前端 store
    store.setLLMConfig(form.value)
    saveMsg.value = '✅ 配置已保存！后续新建会话将使用此配置。'
  } catch (e: unknown) {
    saveError.value = e instanceof Error ? e.message : '保存失败，请检查后端是否启动'
  } finally {
    saving.value = false
  }
}

async function checkBackend() {
  checkingBackend.value = true
  backendOk.value = null
  backendOk.value = await healthCheck()
  checkingBackend.value = false
}

// 页面加载时从后端读取已保存的配置
onMounted(async () => {
  const saved = await getLLMConfig()
  if (saved) {
    form.value = { ...saved }
    store.setLLMConfig(saved)
  }
})
</script>

<template>
  <div class="config-view">
    <div class="config-container">
      <h2 style="margin-bottom:20px; font-size:20px; font-weight:700;">⚙️ LLM 系统配置</h2>

      <!-- 后端连接状态 -->
      <n-card title="后端连接" size="small" style="margin-bottom:16px">
        <n-space align="center">
          <n-tag v-if="backendOk === true" type="success">✅ 连接正常</n-tag>
          <n-tag v-else-if="backendOk === false" type="error">❌ 连接失败</n-tag>
          <n-tag v-else type="default">未检测</n-tag>
          <n-button size="small" :loading="checkingBackend" @click="checkBackend">
            检测连接
          </n-button>
          <span style="font-size:12px;color:#aaa">后端地址: {{ apiBaseUrl }}</span>
        </n-space>
      </n-card>

      <!-- LLM 配置表单 -->
      <n-card title="LLM 配置">
        <n-form :model="form" label-placement="left" label-width="100px">
          <!-- Provider 选择 -->
          <n-form-item label="服务商" path="provider">
            <n-select
              v-model:value="form.provider"
              :options="providerOptions"
              style="max-width:300px"
            />
          </n-form-item>

          <!-- 模型 -->
          <n-form-item label="模型" path="model">
            <n-input
              v-model:value="form.model"
              placeholder="如 gpt-4o、claude-3-5-sonnet-20241022"
              style="max-width:400px"
            />
          </n-form-item>

          <!-- API Key -->
          <n-form-item label="API Key" path="api_key">
            <n-input
              v-model:value="form.api_key"
              type="password"
              show-password-on="click"
              :placeholder="form.provider === 'openai' ? 'sk-...' : 'sk-ant-...'"
              style="max-width:400px"
            />
          </n-form-item>

          <!-- Base URL -->
          <n-form-item label="Base URL" path="base_url">
            <n-input
              v-model:value="form.base_url"
              :placeholder="form.provider === 'openai' ? 'https://api.openai.com/v1（默认）' : 'https://api.anthropic.com（默认）'"
              style="max-width:400px"
            />
            <template #feedback>
              <span style="font-size:12px;color:#aaa">
                使用代理或自定义端点时填写，否则留空
              </span>
            </template>
          </n-form-item>

          <n-divider />

          <n-form-item>
            <n-space>
              <n-button type="primary" :loading="saving" @click="saveConfig">
                保存配置
              </n-button>
              <n-button @click="form = { ...store.llmConfig }">重置</n-button>
            </n-space>
          </n-form-item>
        </n-form>

        <n-alert v-if="saveMsg" type="success" style="margin-top:12px">{{ saveMsg }}</n-alert>
        <n-alert v-if="saveError" type="error" style="margin-top:12px">{{ saveError }}</n-alert>
      </n-card>

      <!-- 当前生效配置 -->
      <n-card title="当前生效配置" size="small" style="margin-top:16px">
        <div style="font-size:13px;line-height:2;color:#555">
          <div>服务商：<strong>{{ store.llmConfig.provider }}</strong></div>
          <div>模型：<strong>{{ store.llmConfig.model }}</strong></div>
          <div>API Key：{{ store.llmConfig.api_key ? '已配置 ✓' : '未配置（将读取环境变量）' }}</div>
          <div v-if="store.llmConfig.base_url">Base URL：{{ store.llmConfig.base_url }}</div>
        </div>
      </n-card>

      <!-- 使用说明 -->
      <n-card title="使用说明" size="small" style="margin-top:16px">
        <div style="font-size:13px;line-height:2;color:#666">
          <p>1. <strong>API Key 必须在此页面配置</strong>，点击「保存配置」后立即生效。</p>
          <p>2. 后端不读取任何 <code>.env</code> 文件，所有密钥通过本页面下发。</p>
          <p>3. 配置保存后，后续所有新建会话自动使用该配置；已有会话不受影响。</p>
          <p>4. 后端需已启动：<code>cd backend && uvicorn app.main:app --reload</code></p>
        </div>
      </n-card>
    </div>
  </div>
</template>

<style scoped>
.config-view {
  padding: 24px;
  min-height: calc(100vh - 56px);
  background: #f5f5f5;
}
.config-container {
  max-width: 640px;
  margin: 0 auto;
}
code {
  background: #f0f0f0;
  padding: 1px 5px;
  border-radius: 3px;
  font-size: 12px;
  color: #d03050;
}
</style>

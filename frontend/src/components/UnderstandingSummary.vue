<script setup lang="ts">
/**
 * UnderstandingSummary 组件 —— 置信度进度条 + 分维度状态展示
 * 对应方案第 5.2 章置信度可视化
 */
import { NProgress, NSpace, NTag } from 'naive-ui'
import type { ConfidenceBreakdown } from '../types/intent'

const props = defineProps<{
  confidence: number
  breakdown: ConfidenceBreakdown
  currentPhase: string
  intentState: string
}>()

const phaseLabels: Record<string, string> = {
  P1: '顶层目标', P2: '成功标准', P3: '约束条件', P4: '背景信息', P5: '输出偏好',
}

const stateColors: Record<string, 'success' | 'warning' | 'info' | 'default'> = {
  INIT: 'default', CLARIFYING: 'info', WAIT_CONFIRM: 'warning',
  MODIFYING: 'warning', CONFIRMED: 'success', FINALIZED: 'success',
}

const stateLabels: Record<string, string> = {
  INIT: '初始化', CLARIFYING: '澄清中', WAIT_CONFIRM: '待确认',
  MODIFYING: '修改中', CONFIRMED: '已确认', FINALIZED: '已完成',
}

const dimensionLabels = [
  { key: 'goal_clarity' as keyof ConfidenceBreakdown, label: '目标清晰度', weight: '30%' },
  { key: 'criteria_spec' as keyof ConfidenceBreakdown, label: '标准明确性', weight: '25%' },
  { key: 'constraint_def' as keyof ConfidenceBreakdown, label: '约束完整性', weight: '20%' },
  { key: 'context_adequ' as keyof ConfidenceBreakdown, label: '背景充分性', weight: '10%' },
  { key: 'pref_clear' as keyof ConfidenceBreakdown, label: '偏好清晰度', weight: '5%' },
  { key: 'confirm_signal' as keyof ConfidenceBreakdown, label: '确认信号', weight: '10%' },
]

function pct(val: number) { return Math.round((val || 0) * 100) }
function progressColor(val: number) {
  const v = val || 0
  if (v >= 0.9) return '#18a058'
  if (v >= 0.6) return '#f0a020'
  return '#d03050'
}
</script>

<template>
  <div class="summary-panel">
    <!-- 整体置信度 -->
    <div class="confidence-header">
      <span class="label">整体置信度</span>
      <n-tag :type="stateColors[intentState] || 'default'" size="small" style="margin-left:8px">
        {{ stateLabels[intentState] || intentState }}
      </n-tag>
      <span class="pct" :style="{color: progressColor(confidence)}">{{ pct(confidence) }}%</span>
    </div>
    <n-progress
      type="line"
      :percentage="pct(confidence)"
      :color="progressColor(confidence)"
      :height="10"
      :border-radius="5"
      :show-indicator="false"
      style="margin-bottom:12px"
    />

    <!-- 当前阶段 -->
    <div class="phase-hint" v-if="currentPhase">
      当前澄清阶段：<strong>{{ phaseLabels[currentPhase] || currentPhase }}</strong>
    </div>

    <!-- 分维度评分 -->
    <div class="dimensions">
      <div
        v-for="dim in dimensionLabels"
        :key="dim.key"
        class="dim-row"
      >
        <span class="dim-label">{{ dim.label }}</span>
        <span class="dim-weight">{{ dim.weight }}</span>
        <div class="dim-bar-wrap">
          <div
            class="dim-bar"
            :style="{
              width: pct(breakdown[dim.key]) + '%',
              background: progressColor(breakdown[dim.key])
            }"
          />
        </div>
        <span class="dim-pct">{{ pct(breakdown[dim.key]) }}%</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.summary-panel {
  background: #fff;
  border-radius: 12px;
  padding: 16px;
  border: 1px solid #e8e8e8;
}
.confidence-header {
  display: flex;
  align-items: center;
  margin-bottom: 8px;
}
.label { font-weight: 600; font-size: 14px; color: #333; }
.pct { margin-left: auto; font-size: 22px; font-weight: 700; }
.phase-hint {
  font-size: 12px; color: #666;
  margin-bottom: 12px;
  padding: 6px 10px;
  background: #f0f9f3;
  border-radius: 6px;
}
.dimensions { display: flex; flex-direction: column; gap: 6px; }
.dim-row {
  display: grid;
  grid-template-columns: 90px 36px 1fr 38px;
  align-items: center;
  gap: 8px;
  font-size: 12px;
}
.dim-label { color: #555; }
.dim-weight { color: #aaa; }
.dim-bar-wrap {
  height: 6px; background: #f0f0f0; border-radius: 3px; overflow: hidden;
}
.dim-bar { height: 100%; border-radius: 3px; transition: width 0.4s; }
.dim-pct { color: #666; text-align: right; }
</style>

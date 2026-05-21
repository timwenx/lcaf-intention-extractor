<script setup lang="ts">
/**
 * IntentCard 组件 —— 单张选项卡片
 * 对应方案第 4.2 章卡片交互设计
 */
import type { IntentCard } from '../types/intent'

defineProps<{
  card: IntentCard
  disabled?: boolean
}>()

const emit = defineEmits<{
  select: [card: IntentCard]
}>()
</script>

<template>
  <div
    class="intent-card"
    :class="{ disabled }"
    @click="!disabled && emit('select', card)"
    role="button"
    :aria-disabled="disabled"
  >
    <div class="card-title">{{ card.title }}</div>
    <div class="card-desc">{{ card.desc }}</div>
  </div>
</template>

<style scoped>
.intent-card {
  border: 1.5px solid #e0e0e0;
  border-radius: 12px;
  padding: 14px 16px;
  cursor: pointer;
  background: #fff;
  transition: border-color 0.2s, box-shadow 0.2s, transform 0.1s;
  flex: 1;
  min-width: 160px;
}
.intent-card:hover:not(.disabled) {
  border-color: #18a058;
  box-shadow: 0 2px 12px rgba(24, 160, 88, 0.15);
  transform: translateY(-2px);
}
.intent-card.disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.card-title {
  font-weight: 600;
  font-size: 14px;
  color: #333;
  margin-bottom: 6px;
  line-height: 1.4;
}
.card-desc {
  font-size: 12px;
  color: #888;
  line-height: 1.5;
}
</style>

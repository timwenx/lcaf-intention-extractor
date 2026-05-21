<script setup lang="ts">
import { RouterView, RouterLink } from 'vue-router'
import { NConfigProvider, NLayout, NLayoutHeader, NLayoutContent, NSpace, NButton } from 'naive-ui'
import { useRoute } from 'vue-router'

const route = useRoute()
</script>

<template>
  <n-config-provider>
    <n-layout style="min-height: 100vh">
      <n-layout-header
        style="padding: 0 24px; height: 56px; display:flex; align-items:center;
               justify-content:space-between; border-bottom: 1px solid #e0e0e0; background:#fff;"
      >
        <span style="font-size:18px; font-weight:700; color:#18a058;">🔗 LCAF · Intention Extractor</span>
        <n-space>
          <RouterLink to="/chat">
            <n-button :type="route.path === '/chat' ? 'primary' : 'default'" size="small">💬 澄清对话</n-button>
          </RouterLink>
          <RouterLink to="/config">
            <n-button :type="route.path === '/config' ? 'primary' : 'default'" size="small">⚙️ LLM 配置</n-button>
          </RouterLink>
        </n-space>
      </n-layout-header>
      <n-layout-content style="padding: 0">
        <RouterView />
      </n-layout-content>
    </n-layout>
  </n-config-provider>
</template>

<style>
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f5f5f5; }
a { text-decoration: none; }
</style>

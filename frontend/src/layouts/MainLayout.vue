
<script setup lang="ts">
import { ref } from 'vue'
import AppNavSidebar from '../components/AppNavSidebar.vue'

const mobileOpen = ref(false)

/**
 * 切换模块时保活的工作区页面（不包含带路径参数的单次详情页）。
 * 退出登录跳转到 /login 会卸载 MainLayout，从而自动清空全部缓存实例。
 */
const cachedViews = [
  'ChatView',
  'AgentView',
  'KnowledgeBaseView',
  'RetrievalLabView',
  'EvaluationView',
  'EvaluationAnalyticsView',
]

function closeMobile() {
  mobileOpen.value = false
}
</script>

<template>
  <div class="app-shell">
    <AppNavSidebar
      class="app-nav-slot"
      :class="{ open: mobileOpen }"
      @navigate="closeMobile"
      @logout="closeMobile"
    />

    <div
      v-if="mobileOpen"
      class="nav-backdrop"
      @click="closeMobile"
    />

    <div class="app-main">
      <button
        class="mobile-menu-btn"
        type="button"
        aria-label="打开菜单"
        @click="mobileOpen = !mobileOpen"
      >
        ☰
      </button>

      <router-view v-slot="{ Component }">
        <KeepAlive :include="cachedViews">
          <component :is="Component" />
        </KeepAlive>
      </router-view>
    </div>
  </div>
</template>

<style scoped>
.app-shell {
  display: flex;
  height: 100vh;
  overflow: hidden;
  padding: 16px;
  gap: 20px;
  background: var(--clay-page-bg);
  color: var(--color-text);
}

/* 左侧固定粘土侧边栏 */
.app-nav-slot {
  flex-shrink: 0;
  height: 100%;
}

.app-main {
  flex: 1;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: visible;
  position: relative;
}

.mobile-menu-btn {
  display: none;
  position: sticky;
  top: 0;
  z-index: 50;
  align-self: flex-start;
  margin: 0 0 12px 0;
  padding: 10px 16px;
  border: 0;
  border-radius: var(--radius-buttons);
  background: var(--clay-card-white-bg);
  color: var(--color-text-strong);
  font-size: 18px;
  font-weight: 800;
  line-height: 1;
  box-shadow: var(--clay-shadow-soft);
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring),
    background 300ms var(--clay-spring);
}

.mobile-menu-btn:hover {
  background: var(--clay-card-pink-bg);
  transform: translateY(-3px);
  box-shadow: var(--clay-shadow-soft-hover);
}

.mobile-menu-btn:active {
  transform: scaleX(1.05) scaleY(0.9) translateY(3px);
  box-shadow: var(--clay-shadow-soft-pressed);
}

.nav-backdrop {
  display: none;
}

@media (max-width: 900px) {
  .app-shell {
    padding: 10px;
    gap: 0;
  }

  .mobile-menu-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }

  .nav-backdrop {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 150;
    background: rgba(124, 63, 88, 0.25);
    backdrop-filter: blur(6px);
    -webkit-backdrop-filter: blur(6px);
    animation: fade-in 0.24s ease;
  }
}
</style>

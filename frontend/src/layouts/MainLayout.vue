
<script setup lang="ts">
import { ref } from 'vue'
import AppNavSidebar from '../components/AppNavSidebar.vue'

const mobileOpen = ref(false)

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

      <router-view />
    </div>
  </div>
</template>

<style scoped>
.app-shell {
  display: flex;
  height: 100vh;
  overflow: hidden;
  background:
    radial-gradient(
      1200px 600px at 85% -10%,
      rgba(99, 102, 241, 0.06),
      transparent 60%
    ),
    #f6f8fc;
  color: var(--color-slate-800);
}

/* 左侧固定侧边栏（始终存在，不随路由卸载） */
.app-nav-slot {
  flex-shrink: 0;
  height: 100%;
}

.app-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  position: relative;
}

.mobile-menu-btn {
  display: none;
  position: sticky;
  top: 0;
  z-index: 50;
  align-self: flex-start;
  margin: 12px 0 0 12px;
  padding: 8px 13px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-bg);
  color: var(--color-slate-600);
  font-size: 17px;
  line-height: 1;
  box-shadow: var(--shadow-sm);
  transition:
    border-color var(--transition-fast),
    color var(--transition-fast),
    transform var(--transition-fast);
}

.mobile-menu-btn:hover {
  border-color: var(--color-primary-300);
  color: var(--color-primary);
  transform: translateY(-1px);
}

.nav-backdrop {
  display: none;
}

@media (max-width: 900px) {
  .mobile-menu-btn {
    display: inline-block;
  }

  .nav-backdrop {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 150;
    background: rgba(15, 23, 42, 0.45);
    backdrop-filter: blur(3px);
    -webkit-backdrop-filter: blur(3px);
    animation: fade-in 0.2s var(--ease-out);
  }
}
</style>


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
  background: #f8fafc;
  color: #1e293b;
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
  padding: 8px 12px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: white;
  color: #334155;
  font-size: 18px;
  cursor: pointer;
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
  }
}
</style>

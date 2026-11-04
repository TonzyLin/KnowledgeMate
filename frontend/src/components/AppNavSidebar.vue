
<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { chatSidebarVisible } from '../stores/uiState'
import { logout } from '../api/auth'

defineProps<{
  open?: boolean
}>()

const emit = defineEmits<{
  navigate: []
  logout: []
}>()

const route = useRoute()
const router = useRouter()

interface NavItem {
  path: string
  icon: string
  label: string
  /** 是否为二级/子页面（用于缩进展示） */
  child?: boolean
}

const navItems: NavItem[] = [
  { path: '/', icon: '💬', label: '智能问答' },
  { path: '/agent', icon: '🤖', label: '智能助手' },
  { path: '/knowledge', icon: '📚', label: '知识库管理' },
  { path: '/retrieval', icon: '🔍', label: '检索实验室' },
  { path: '/evaluation', icon: '📊', label: 'RAG 评估' },
  {
    path: '/evaluation/analytics',
    icon: '📈',
    label: '实验分析',
    child: true,
  },
]

const username = computed(
  () => localStorage.getItem('username') || '当前用户',
)

function isActive(path: string): boolean {
  if (path === '/') return route.path === '/'
  if (path === '/evaluation') {
    return (
      route.path.startsWith('/evaluation') &&
      route.path !== '/evaluation/analytics'
    )
  }
  return route.path.startsWith(path)
}

/**
 * 仅在智能问答页、且「最近对话」侧边栏已收起时，
 * 在主侧边栏中部显示展开按钮。
 */
const showExpandChatSidebar = computed(
  () => route.name === 'chat' && !chatSidebarVisible.value,
)

function expandChatSidebar() {
  chatSidebarVisible.value = true
}

function handleNavigate(path: string) {
  if (route.path !== path) {
    router.push(path)
  }
  emit('navigate')
}

async function handleLogout() {
  // 先撤销服务端刷新令牌，再清理本地展示信息
  await logout()

  localStorage.removeItem('username')
  emit('logout')
  router.push('/login')
}
</script>

<template>
  <aside class="app-nav" :class="{ open }">
    <div class="brand">
      <div class="brand-icon">K</div>
      <span class="brand-text">KnowledgeMate</span>

      <!-- 与「最近对话」侧边栏的收起按钮同形态：放在品牌行右侧 -->
      <button
        v-if="showExpandChatSidebar"
        class="expand-chat-button"
        type="button"
        title="展开最近对话"
        aria-label="展开最近对话"
        @click="expandChatSidebar"
      >
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <path
            d="M8 5l5 5-5 5"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
          <path
            d="M4.5 4.5v11"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
          />
        </svg>
      </button>
    </div>

    <nav class="nav-section">
      <div class="nav-label">工作空间</div>

      <button
        v-for="item in navItems"
        :key="item.path"
        type="button"
        class="nav-item"
        :class="{ active: isActive(item.path), child: item.child }"
        @click="handleNavigate(item.path)"
      >
        <span class="nav-icon">{{ item.icon }}</span>
        <span class="nav-text">{{ item.label }}</span>
      </button>
    </nav>

    <div class="sidebar-bottom">
      <div class="user-avatar">
        {{ username.charAt(0).toUpperCase() || 'U' }}
      </div>

      <div class="user-info">
        <div class="user-name">{{ username }}</div>
        <div class="user-role">Personal Workspace</div>
      </div>

      <button
        class="logout-button"
        title="退出登录"
        @click="handleLogout"
      >
        ↪
      </button>
    </div>
  </aside>
</template>

<style scoped>
.app-nav {
  position: relative;
  width: 250px;
  min-width: 250px;
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: 24px 16px 16px;
  background: #111827;
  color: #e5e7eb;
  box-sizing: border-box;
}

.brand {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 0 6px;
  font-size: 15px;
  font-weight: 700;
  margin-bottom: 36px;
}

.brand-icon {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  border-radius: 10px;
  background: #6366f1;
  color: white;
  font-size: 19px;
}

/* 占满剩余宽度，把右侧的展开按钮推到行尾 */
.brand-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.nav-section {
  display: flex;
  flex-direction: column;
  gap: 6px;
  overflow-y: auto;
}

.nav-label {
  padding: 0 12px;
  margin-bottom: 8px;
  color: #64748b;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 1px;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 10px 12px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: #cbd5e1;
  font-size: 14px;
  line-height: 1.4;
  text-align: left;
  cursor: pointer;
  transition: background 0.2s, color 0.2s;
}

.nav-item:hover {
  background: #1f2937;
  color: #fff;
}

.nav-item.active {
  background: #312e81;
  color: #fff;
}

/* 二级页面不缩进，保证图标与文字列对齐；用颜色区分层级 */
.nav-item.child {
  color: #94a3b8;
}

.nav-icon {
  width: 22px;
  flex-shrink: 0;
  text-align: center;
  font-size: 15px;
  line-height: 1;
}

.nav-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sidebar-bottom {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: auto;
  padding: 16px 4px 4px;
  border-top: 1px solid #293548;
}

.user-avatar {
  width: 34px;
  height: 34px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: #4f46e5;
  color: white;
  font-size: 14px;
}

.user-info {
  flex: 1;
  min-width: 0;
}

.user-name {
  font-size: 13px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.user-role {
  margin-top: 3px;
  color: #94a3b8;
  font-size: 11px;
}

.logout-button {
  border: 0;
  background: transparent;
  color: #94a3b8;
  font-size: 20px;
  cursor: pointer;
  line-height: 1;
}

.logout-button:hover {
  color: #fff;
}

/*
 * 展开「最近对话」侧边栏：品牌行右侧的普通图标按钮，
 * 与 ConversationSidebar 的收起按钮保持一致的形态与位置。
 */
.expand-chat-button {
  flex-shrink: 0;
  width: 24px;
  height: 24px;
  display: grid;
  place-items: center;
  padding: 0;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: #94a3b8;
  cursor: pointer;
  transition: background 0.15s, color 0.15s;
}

.expand-chat-button svg {
  width: 15px;
  height: 15px;
}

.expand-chat-button:hover {
  background: #1f2937;
  color: #fff;
}

/* 移动端抽屉：默认隐藏，open 时滑入 */
@media (max-width: 900px) {
  .app-nav {
    position: fixed;
    top: 0;
    left: 0;
    z-index: 200;
    transform: translateX(-100%);
    transition: transform 0.25s ease;
    box-shadow: 0 0 40px rgba(0, 0, 0, 0.4);
  }

  .app-nav.open {
    transform: translateX(0);
  }
}
</style>

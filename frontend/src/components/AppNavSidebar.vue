
<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { logout } from '../api/auth'
import {
  hasUnreadCompletion,
  isAgentRunning,
  resetAgentStore,
} from '../stores/agentStore'
import {
  chatHasUnread,
  chatStreaming,
  evaluationHasUnread,
  evaluationRunning,
  resetModuleActivity,
} from '../stores/uiState'
import AppIcon from './AppIcon.vue'
import type { IconName } from './AppIcon.vue'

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
  icon: IconName
  label: string
}

/** 顶级常驻导航 */
const navItems: NavItem[] = [
  { path: '/', icon: 'chat', label: '智能问答' },
  { path: '/agent', icon: 'bot', label: '智能助手' },
  { path: '/knowledge', icon: 'library', label: '知识库管理' },
]

/** 「实验与测试」分组下的二级目录 */
const labChildren: NavItem[] = [
  { path: '/retrieval', icon: 'search', label: '检索实验室' },
  { path: '/evaluation', icon: 'chart-bar', label: 'RAG 评估' },
  { path: '/evaluation/analytics', icon: 'chart-line', label: '实验分析' },
]

/** 当前路由是否属于实验与测试分组 */
function isLabSection(path: string): boolean {
  return (
    path.startsWith('/retrieval') || path.startsWith('/evaluation')
  )
}

/** 分组展开状态：位于分组内时默认展开 */
const expanded = ref(isLabSection(route.path))

function toggleLab() {
  expanded.value = !expanded.value
}

watch(
  () => route.path,
  (path) => {
    // 进入分组内任一页面时自动展开，避免激活项被折叠隐藏
    if (isLabSection(path)) expanded.value = true
  },
)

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

function handleNavigate(path: string) {
  if (route.path !== path) {
    router.push(path)
  }
  emit('navigate')
}

function getNavBadge(path: string): 'running' | 'ready' | null {
  if (path === '/') {
    if (chatStreaming.value) return 'running'
    if (chatHasUnread.value) return 'ready'
    return null
  }

  if (path === '/agent') {
    if (isAgentRunning.value) return 'running'
    if (hasUnreadCompletion.value) return 'ready'
    return null
  }

  if (path === '/evaluation') {
    if (evaluationRunning.value) return 'running'
    if (evaluationHasUnread.value) return 'ready'
    return null
  }

  return null
}

function getNavBadgeTitle(path: string): string {
  const status = getNavBadge(path)
  if (status === 'running') return '任务正在后台执行'
  if (status === 'ready') return '后台任务已完成，点击查看'
  return ''
}

async function handleLogout() {
  // 中止可能仍在后台运行的智能助手任务并清理本地会话记录
  resetAgentStore()
  resetModuleActivity()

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
    </div>

    <nav class="nav-section">
      <div class="nav-label">工作空间</div>

      <button
        v-for="item in navItems"
        :key="item.path"
        type="button"
        class="nav-item"
        :class="{ active: isActive(item.path) }"
        @click="handleNavigate(item.path)"
      >
        <span class="nav-icon"><AppIcon :name="item.icon" :size="17" /></span>
        <span class="nav-text">{{ item.label }}</span>
        <span
          v-if="getNavBadge(item.path)"
          class="nav-badge"
          :class="getNavBadge(item.path)"
          :title="getNavBadgeTitle(item.path)"
        />
      </button>

      <!-- 实验与测试：可展开/收起的父级分组 -->
      <div class="nav-group">
        <button
          type="button"
          class="nav-item group-toggle"
          :class="{ 'group-active': isLabSection(route.path) }"
          @click="toggleLab"
        >
          <span class="nav-icon"><AppIcon name="flask" :size="17" /></span>
          <span class="nav-text">实验与测试</span>
          <span
            v-if="!expanded && getNavBadge('/evaluation')"
            class="nav-badge"
            :class="getNavBadge('/evaluation')"
            :title="getNavBadgeTitle('/evaluation')"
          />
          <svg
            class="chevron"
            :class="{ open: expanded }"
            viewBox="0 0 20 20"
            aria-hidden="true"
          >
            <path
              d="M7 8l3 3 3-3"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </button>

        <div v-show="expanded" class="sub-menu">
          <button
            v-for="child in labChildren"
            :key="child.path"
            type="button"
            class="nav-item sub-item"
            :class="{ active: isActive(child.path) }"
            @click="handleNavigate(child.path)"
          >
            <span class="nav-icon"><AppIcon :name="child.icon" :size="16" /></span>
            <span class="nav-text">{{ child.label }}</span>
            <span
              v-if="getNavBadge(child.path)"
              class="nav-badge"
              :class="getNavBadge(child.path)"
              :title="getNavBadgeTitle(child.path)"
            />
          </button>
        </div>
      </div>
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
        <AppIcon name="logout" :size="16" />
      </button>
    </div>
  </aside>
</template>

<style scoped>
/* 粘土卡片侧边栏：超大圆角、奶油渐变、内外双阴影 */
.app-nav {
  position: relative;
  width: 262px;
  min-width: 262px;
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: 24px 18px 20px;
  border-radius: var(--radius-cards);
  background: var(--clay-card-bg);
  color: var(--color-text);
  box-shadow: var(--clay-shadow-card);
  box-sizing: border-box;
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 8px;
  font-size: 18px;
  font-weight: 800;
  letter-spacing: -0.01em;
  margin-bottom: 28px;
  color: var(--color-amber-strong);
}

/* 品牌图标：粉色粘土糖果块，轻微倾斜增加手工感 */
.brand-icon {
  width: 42px;
  height: 42px;
  display: grid;
  place-items: center;
  border-radius: 16px;
  background: var(--clay-btn-pink-bg);
  color: #ffffff;
  font-size: 21px;
  font-weight: 800;
  text-shadow: 0 1px 2px rgba(124, 63, 88, 0.25);
  box-shadow: var(--clay-shadow-pink);
  transform: rotate(-2deg);
  transition: transform 300ms var(--clay-spring);
}

.brand:hover .brand-icon {
  transform: rotate(2deg) scale(1.06);
}

.nav-section {
  display: flex;
  flex-direction: column;
  gap: 10px;
  overflow-y: auto;
  padding: 4px;
  margin: -4px;
}

.nav-label {
  padding: 0 14px;
  margin-bottom: 4px;
  color: var(--color-text-subtle);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 12px 16px;
  border: 0;
  border-radius: var(--radius-buttons);
  background: transparent;
  color: var(--color-text);
  font-size: 15px;
  font-weight: 700;
  line-height: 1.4;
  text-align: left;
  transition:
    background 280ms var(--clay-spring),
    color 240ms ease,
    box-shadow 280ms var(--clay-spring),
    transform 300ms var(--clay-spring);
}

.nav-item:hover {
  background: linear-gradient(145deg, #ffffff 0%, #fff4dc 100%);
  color: var(--color-text-strong);
  box-shadow: var(--clay-shadow-soft);
  transform: translateY(-2px);
}

.nav-item:active {
  transform: scaleX(1.04) scaleY(0.92) translateY(3px);
}

/* 激活项：粘土粉凸起胶囊 + 白字 */
.nav-item.active {
  background: var(--clay-btn-pink-bg);
  color: #ffffff;
  font-weight: 800;
  text-shadow: 0 1px 2px rgba(124, 63, 88, 0.22);
  box-shadow: var(--clay-shadow-pink);
}

.nav-item.active:hover {
  background: var(--clay-btn-pink-hover-bg);
  color: #ffffff;
  transform: translateY(-2px);
  box-shadow: var(--clay-shadow-pink-hover);
}

/* ===== 实验与测试折叠分组 ===== */
.nav-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.group-toggle {
  cursor: pointer;
}

.group-toggle .chevron {
  flex-shrink: 0;
  width: 18px;
  height: 18px;
  margin-left: auto;
  color: var(--color-text-subtle);
  transition: transform 300ms var(--clay-spring);
}

.group-toggle .nav-badge + .chevron {
  margin-left: 0;
}

.group-toggle .chevron.open {
  transform: rotate(180deg);
}

.group-toggle.group-active {
  background: var(--clay-card-lavender-bg);
  color: var(--color-lavender-ink);
  box-shadow: var(--clay-shadow-soft);
}

.group-toggle.group-active .chevron {
  color: var(--color-lavender-ink);
}

/* 二级目录：圆润粉彩内嵌区块 */
.sub-menu {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 2px 4px 4px 12px;
  padding: 10px;
  border-radius: 22px;
  background: linear-gradient(180deg, rgba(245, 236, 224, 0.72) 0%, rgba(255, 250, 240, 0.75) 100%);
  box-shadow: var(--clay-shadow-input);
}

.nav-item.sub-item {
  gap: 10px;
  padding: 10px 14px;
  border-radius: 18px;
  font-size: 14px;
  font-weight: 700;
  color: var(--color-text-muted);
}

.nav-item.sub-item .nav-icon {
  width: 18px;
}

.nav-item.sub-item:hover {
  background: #ffffff;
  color: var(--color-lavender-ink);
}

.nav-item.sub-item.active {
  background: var(--clay-btn-lavender-bg);
  color: #ffffff;
  box-shadow:
    5px 5px 12px rgba(196, 181, 253, 0.55),
    -4px -4px 10px rgba(255, 255, 255, 0.85),
    inset 3px 3px 6px rgba(255, 255, 255, 0.45),
    inset -3px -3px 6px rgba(91, 61, 168, 0.2);
}

.nav-icon {
  width: 22px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  color: currentColor;
}

.nav-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.nav-badge {
  width: 9px;
  height: 9px;
  margin-left: auto;
  border-radius: 50%;
  flex-shrink: 0;
}

.nav-badge.running {
  background: var(--color-clay-pink-deep);
  box-shadow: 0 0 0 3px rgba(244, 114, 182, 0.25);
  animation: nav-pulse 1.2s infinite;
}

.nav-item.active .nav-badge.running {
  background: #ffffff;
  box-shadow: 0 0 0 3px rgba(255, 255, 255, 0.3);
}

.nav-badge.ready {
  background: #10b981;
  box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.22);
}

@keyframes nav-pulse {
  0%,
  100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.45;
    transform: scale(0.8);
  }
}

.sidebar-bottom {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: auto;
  padding: 14px;
  border-radius: 24px;
  background: var(--clay-card-mint-bg);
  box-shadow:
    6px 6px 14px rgba(124, 63, 88, 0.07),
    -4px -4px 10px rgba(255, 255, 255, 0.8),
    inset 3px 3px 6px rgba(255, 255, 255, 0.7),
    inset -3px -3px 6px rgba(15, 95, 72, 0.09);
}

.user-avatar {
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 16px;
  background: var(--clay-btn-mint-bg);
  color: var(--color-mint-ink);
  font-size: 16px;
  font-weight: 800;
  box-shadow:
    3px 3px 8px rgba(15, 95, 72, 0.14),
    -3px -3px 6px rgba(255, 255, 255, 0.8),
    inset 2px 2px 4px rgba(255, 255, 255, 0.65),
    inset -2px -2px 4px rgba(15, 95, 72, 0.12);
}

.user-info {
  flex: 1;
  min-width: 0;
}

.user-name {
  font-size: 14px;
  font-weight: 800;
  color: var(--color-mint-ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.user-role {
  margin-top: 2px;
  color: rgba(15, 95, 72, 0.72);
  font-size: 12px;
  font-weight: 600;
}

.logout-button {
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
  border: 0;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.72);
  color: var(--color-mint-ink);
  box-shadow: var(--clay-shadow-badge);
}

.logout-button:hover {
  background: var(--clay-card-peach-bg);
  color: var(--color-peach-ink);
  transform: translateY(-2px);
  box-shadow: var(--clay-shadow-soft);
}

/* 移动端粘土抽屉 */
@media (max-width: 900px) {
  .app-nav {
    position: fixed;
    top: 12px;
    bottom: 12px;
    left: 12px;
    height: auto;
    z-index: 200;
    transform: translateX(calc(-100% - 24px));
    transition: transform 320ms var(--clay-spring);
    box-shadow: var(--clay-shadow-modal);
  }

  .app-nav.open {
    transform: translateX(0);
  }
}
</style>

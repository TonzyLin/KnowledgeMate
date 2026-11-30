
<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { logout } from '../api/auth'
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
/* 浅色侧边栏：与内容区同属浅色体系，靠 1px 描边区分层级 */
.app-nav {
  position: relative;
  width: 248px;
  min-width: 248px;
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: 24px 16px 16px;
  background: var(--sidebar-bg);
  border-right: 1px solid var(--sidebar-border);
  color: var(--color-slate-700);
  box-sizing: border-box;
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 8px;
  font-size: 16px;
  font-weight: 600;
  letter-spacing: -0.01em;
  margin-bottom: 32px;
  color: var(--color-slate-900);
}

/* 品牌图标：实色企业蓝，不用渐变 */
.brand-icon {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  border-radius: 10px;
  background: var(--color-primary);
  color: #fff;
  font-size: 18px;
  font-weight: 700;
  box-shadow: var(--shadow-xs);
}

.nav-section {
  display: flex;
  flex-direction: column;
  gap: 2px;
  overflow-y: auto;
}

.nav-label {
  padding: 0 12px;
  margin-bottom: 8px;
  color: var(--color-text-subtle);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.08em;
}

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 9px 12px;
  border: 0;
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--sidebar-text);
  font-size: 14px;
  line-height: 1.4;
  text-align: left;
  transition:
    background var(--transition-fast),
    color var(--transition-fast);
}

.nav-item:hover {
  background: var(--color-slate-100);
  color: var(--color-slate-900);
}

/* 激活项：浅蓝底 + 企业蓝文字，左侧 3px 实色指示条 */
.nav-item.active {
  background: var(--sidebar-active);
  color: var(--color-primary);
  font-weight: 600;
}

.nav-item.active::before {
  content: '';
  position: absolute;
  left: 0;
  top: 50%;
  transform: translateY(-50%);
  width: 3px;
  height: 18px;
  border-radius: var(--radius-full);
  background: var(--color-primary);
}

/* ===== 实验与测试折叠分组 ===== */
.nav-group {
  display: flex;
  flex-direction: column;
}

.group-toggle {
  cursor: pointer;
}

.group-toggle .chevron {
  flex-shrink: 0;
  width: 16px;
  height: 16px;
  color: var(--color-text-subtle);
  transition: transform var(--transition-fast);
}

.group-toggle .chevron.open {
  transform: rotate(180deg);
}

.group-toggle.group-active {
  color: var(--color-primary);
  font-weight: 600;
}

/* 二级目录：左侧竖线表达层级 */
.sub-menu {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin: 4px 0 2px 22px;
  padding-left: 12px;
  border-left: 1px solid var(--color-slate-200);
}

.nav-item.sub-item {
  gap: 10px;
  padding: 7px 10px;
  font-size: 13px;
  color: var(--color-slate-500);
}

.nav-item.sub-item .nav-icon {
  width: 18px;
  font-size: 13px;
}

.nav-item.sub-item:hover {
  color: var(--color-slate-900);
}

.nav-item.sub-item.active {
  color: var(--color-primary);
  font-weight: 600;
}

.nav-item.sub-item.active::before {
  display: none;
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

.sidebar-bottom {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: auto;
  padding: 16px 4px 4px;
  border-top: 1px solid var(--sidebar-border);
}

.user-avatar {
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: var(--color-primary);
  color: #fff;
  font-size: 14px;
  font-weight: 600;
}

.user-info {
  flex: 1;
  min-width: 0;
}

.user-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-slate-900);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.user-role {
  margin-top: 2px;
  color: var(--color-text-subtle);
  font-size: 12px;
}

.logout-button {
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  border: 0;
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--color-text-subtle);
  font-size: 18px;
  line-height: 1;
  transition:
    background var(--transition-fast),
    color var(--transition-fast);
}

.logout-button:hover {
  background: var(--color-danger-50);
  color: var(--color-danger-600);
}

/* 移动端抽屉 */
@media (max-width: 900px) {
  .app-nav {
    position: fixed;
    top: 0;
    left: 0;
    z-index: 200;
    transform: translateX(-100%);
    transition: transform 0.2s var(--ease-out);
    box-shadow: 0 12px 32px rgba(15, 23, 42, 0.16);
  }

  .app-nav.open {
    transform: translateX(0);
  }
}
</style>

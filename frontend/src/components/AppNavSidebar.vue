
<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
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
}

/** 顶级常驻导航 */
const navItems: NavItem[] = [
  { path: '/', icon: '💬', label: '智能问答' },
  { path: '/agent', icon: '🤖', label: '智能助手' },
  { path: '/knowledge', icon: '📚', label: '知识库管理' },
]

/** 「实验与测试」分组下的二级目录 */
const labChildren: NavItem[] = [
  { path: '/retrieval', icon: '🔍', label: '检索实验室' },
  { path: '/evaluation', icon: '📊', label: 'RAG 评估' },
  { path: '/evaluation/analytics', icon: '📈', label: '实验分析' },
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
        <span class="nav-icon">{{ item.icon }}</span>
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
          <span class="nav-icon">🧪</span>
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
            <span class="nav-icon">{{ child.icon }}</span>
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
  background:
    radial-gradient(
      420px 240px at -20% 0%,
      rgba(99, 102, 241, 0.18),
      transparent 65%
    ),
    var(--sidebar-bg);
  color: #e5e7eb;
  box-sizing: border-box;
}

.brand {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 0 8px;
  font-size: 16px;
  font-weight: 700;
  letter-spacing: 0.2px;
  margin-bottom: 34px;
  color: #fff;
}

.brand-icon {
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
  border-radius: 11px;
  background: linear-gradient(135deg, #818cf8 0%, #6366f1 45%, #4f46e5 100%);
  color: #fff;
  font-size: 19px;
  font-weight: 700;
  box-shadow:
    0 6px 16px -4px rgba(99, 102, 241, 0.55),
    inset 0 1px 0 rgba(255, 255, 255, 0.25);
}

.nav-section {
  display: flex;
  flex-direction: column;
  gap: 4px;
  overflow-y: auto;
}

.nav-label {
  padding: 0 12px;
  margin-bottom: 8px;
  color: var(--sidebar-text-muted);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 1.4px;
}

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 10px 12px;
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
  background: rgba(148, 163, 184, 0.1);
  color: #fff;
}

.nav-item.active {
  background: var(--sidebar-active);
  color: #fff;
  font-weight: 600;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06);
}

/* 激活项左侧的指示条 */
.nav-item.active::before {
  content: '';
  position: absolute;
  left: -4px;
  top: 50%;
  transform: translateY(-50%);
  width: 3px;
  height: 18px;
  border-radius: var(--radius-full);
  background: linear-gradient(180deg, #818cf8, #6366f1);
  box-shadow: 0 0 10px rgba(99, 102, 241, 0.8);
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
  color: var(--sidebar-text-muted);
  transition: transform var(--transition-fast);
}

.group-toggle .chevron.open {
  transform: rotate(180deg);
}

.group-toggle.group-active {
  color: #fff;
}

/* 二级目录：左侧竖线表达层级，整体缩进 */
.sub-menu {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin: 4px 0 2px 22px;
  padding-left: 12px;
  border-left: 1px solid var(--sidebar-border);
}

/* 二级菜单项：更小字号、弱化颜色，激活时高亮 */
.nav-item.sub-item {
  gap: 10px;
  padding: 8px 10px;
  font-size: 13px;
  color: var(--sidebar-text-muted);
}

.nav-item.sub-item .nav-icon {
  width: 18px;
  font-size: 13px;
}

.nav-item.sub-item:hover {
  color: #fff;
}

.nav-item.sub-item.active {
  color: #fff;
  font-weight: 600;
}

/* 二级项不重复显示左侧发光指示条（已有竖线层级），用背景高亮即可 */
.nav-item.sub-item.active::before {
  display: none;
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
  border-top: 1px solid var(--sidebar-border);
}

.user-avatar {
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: linear-gradient(135deg, #818cf8, #4f46e5);
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  box-shadow: 0 4px 12px -3px rgba(79, 70, 229, 0.5);
}

.user-info {
  flex: 1;
  min-width: 0;
}

.user-name {
  font-size: 13px;
  font-weight: 600;
  color: #e2e8f0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.user-role {
  margin-top: 3px;
  color: var(--sidebar-text-muted);
  font-size: 11px;
}

.logout-button {
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  border: 0;
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--sidebar-text-muted);
  font-size: 18px;
  line-height: 1;
  transition:
    background var(--transition-fast),
    color var(--transition-fast);
}

.logout-button:hover {
  background: rgba(220, 38, 38, 0.18);
  color: #fca5a5;
}

/* 移动端抽屉：默认隐藏，open 时滑入 */
@media (max-width: 900px) {
  .app-nav {
    position: fixed;
    top: 0;
    left: 0;
    z-index: 200;
    transform: translateX(-100%);
    transition: transform 0.28s var(--ease-out);
    box-shadow: 0 0 40px rgba(0, 0, 0, 0.4);
  }

  .app-nav.open {
    transform: translateX(0);
  }
}
</style>

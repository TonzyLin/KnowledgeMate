
import { createRouter, createWebHistory } from 'vue-router'

import LoginView from '../views/LoginView.vue'
import ChatView from '../views/ChatView.vue'
import KnowledgeBaseView from '../views/KnowledgeBaseView.vue'
import RetrievalLabView from '../views/RetrievalLabView.vue'
import EvaluationView from '../views/EvaluationView.vue'
import EvaluationAnalyticsView from '../views/EvaluationAnalyticsView.vue'
import EvaluationRunDetailView from '../views/EvaluationRunDetailView.vue'
import AgentView from '../views/AgentView.vue'
import MainLayout from '../layouts/MainLayout.vue'
import { isAuthenticated, restoreSession } from '../utils/authSession'

const router = createRouter({
  history: createWebHistory(),

  routes: [
    {
      path: '/login',
      name: 'login',
      component: LoginView,
    },
    {
      // 所有登录后页面共用固定侧边栏布局
      path: '/',
      component: MainLayout,
      meta: { requiresAuth: true },
      children: [
        {
          path: '',
          name: 'chat',
          component: ChatView,
        },
        {
          path: 'knowledge',
          name: 'knowledge',
          component: KnowledgeBaseView,
        },
        {
          path: 'agent',
          name: 'agent',
          component: AgentView,
        },
        {
          path: 'retrieval',
          name: 'retrieval',
          component: RetrievalLabView,
        },
        {
          path: 'evaluation',
          name: 'evaluation',
          component: EvaluationView,
        },
        {
          path: 'evaluation/analytics',
          name: 'evaluation-analytics',
          component: EvaluationAnalyticsView,
        },
        {
          path: 'evaluation/runs/:runId',
          name: 'evaluation-run-detail',
          component: EvaluationRunDetailView,
        },
      ],
    },
  ],
})

router.beforeEach(async (to) => {
  // 刷新页面后内存令牌为空，先用 httpOnly Cookie 静默恢复会话
  let authenticated = isAuthenticated()

  if (!authenticated) {
    authenticated = await restoreSession()
  }

  if (to.meta.requiresAuth && !authenticated) {
    return '/login'
  }

  if (to.path === '/login' && authenticated) {
    return '/'
  }

  return true
})

export default router

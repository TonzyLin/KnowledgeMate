import { ref } from 'vue'

/**
 * 智能问答页「最近对话」侧边栏是否展开。
 *
 * 收起按钮位于对话侧边栏中部，展开按钮位于主侧边栏（全局导航）中部，
 * 两个按钮分布在不同组件中，因此用模块级共享状态保持同步。
 */
export const chatSidebarVisible = ref(true)

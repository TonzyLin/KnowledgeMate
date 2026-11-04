import { ref } from 'vue'

/**
 * 智能问答页「最近对话」侧边栏是否展开。
 *
 * 侧栏默认常驻显示；问答横栏左侧的展开按钮可在其隐藏时重新展开。
 */
export const chatSidebarVisible = ref(true)

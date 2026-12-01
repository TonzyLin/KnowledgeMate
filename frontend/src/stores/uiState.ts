import { ref } from 'vue'

/**
 * 智能问答页「最近对话」侧边栏是否展开。
 *
 * 侧栏默认常驻显示；问答横栏左侧的展开按钮可在其隐藏时重新展开。
 */
export const chatSidebarVisible = ref(true)

/** 跨模块后台运行与未读完成提醒（用于侧边栏状态点） */
export const chatStreaming = ref(false)
export const chatHasUnread = ref(false)
export const evaluationRunning = ref(false)
export const evaluationHasUnread = ref(false)

export function resetModuleActivity(): void {
  chatStreaming.value = false
  chatHasUnread.value = false
  evaluationRunning.value = false
  evaluationHasUnread.value = false
}

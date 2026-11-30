<script setup lang="ts">
import AppIcon from './AppIcon.vue'
import { nextTick, onMounted, ref } from 'vue'
import {
  deleteConversation,
  getConversations,
  renameConversation,
  type ConversationItem,
} from '../api/conversations'

const props = defineProps<{
  currentConversationId: string | null
  /** 正在生成回答时为 true：此时删除当前会话会导致流式结果无处落库 */
  busy?: boolean
}>()

const emit = defineEmits<{
  select: [conversationId: string]
  new: []
  collapse: []
  deleted: [conversationId: string]
}>()

const conversations = ref<ConversationItem[]>([])
const loading = ref(false)
const errorMessage = ref('')
const offset = ref(0)
const pageSize = 30
const hasMore = ref(true)

// 重命名状态
const renamingId = ref<string | null>(null)
const renameValue = ref('')
const savingId = ref<string | null>(null)
let renameInputEl: HTMLInputElement | null = null

// 删除状态
const deletingId = ref<string | null>(null)

async function loadConversations(reset = false) {
  if (loading.value) return

  if (reset) {
    offset.value = 0
    hasMore.value = true
    conversations.value = []
  }

  if (!hasMore.value) return

  loading.value = true
  errorMessage.value = ''

  try {
    const result = await getConversations(pageSize, offset.value)
    const items = result.conversations || []

    conversations.value = reset
      ? items
      : [...conversations.value, ...items]

    offset.value += items.length
    hasMore.value = items.length === pageSize
  } catch (error) {
    errorMessage.value =
      error instanceof Error
        ? error.message
        : '加载会话列表失败'
  } finally {
    loading.value = false
  }
}

function formatDate(value: string) {
  if (!value) return ''

  const date = new Date(value)

  if (Number.isNaN(date.getTime())) return ''

  const now = new Date()
  const sameDay =
    date.getFullYear() === now.getFullYear() &&
    date.getMonth() === now.getMonth() &&
    date.getDate() === now.getDate()

  if (sameDay) {
    return date.toLocaleTimeString([], {
      hour: '2-digit',
      minute: '2-digit',
    })
  }

  return date.toLocaleDateString()
}

/**
 * 进入重命名态。
 * 用内联输入框而不是 prompt，避免打断视线、也方便撤销。
 */
function startRename(item: ConversationItem) {
  if (deletingId.value) return

  renamingId.value = item.conversation_id
  renameValue.value = item.title || ''

  nextTick(() => {
    renameInputEl?.focus()
    renameInputEl?.select()
  })
}

function setRenameInput(el: unknown) {
  renameInputEl = (el as HTMLInputElement | null) ?? null
}

function cancelRename() {
  renamingId.value = null
  renameValue.value = ''
  renameInputEl = null
}

async function submitRename(item: ConversationItem) {
  // Enter 与 blur 都会触发，用当前重命名目标做幂等保护
  if (renamingId.value !== item.conversation_id) return
  if (savingId.value) return

  const nextTitle = renameValue.value.trim()
  const previousTitle = item.title || ''

  if (!nextTitle || nextTitle === previousTitle) {
    cancelRename()
    return
  }

  savingId.value = item.conversation_id
  errorMessage.value = ''

  try {
    const updated = await renameConversation(
      item.conversation_id,
      nextTitle,
    )

    item.title = updated.title || nextTitle
    cancelRename()
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : '重命名失败'
    // 保留输入内容，方便用户修改后重试
    nextTick(() => renameInputEl?.focus())
  } finally {
    savingId.value = null
  }
}

async function removeConversation(item: ConversationItem) {
  if (deletingId.value) return

  if (props.busy && item.conversation_id === props.currentConversationId) {
    errorMessage.value = '正在生成回答，请等回答结束后再删除当前会话'
    return
  }

  const confirmed = window.confirm(
    `确定删除会话「${item.title || '新对话'}」吗？\n删除后对话记录无法恢复。`,
  )

  if (!confirmed) return

  deletingId.value = item.conversation_id
  errorMessage.value = ''

  try {
    await deleteConversation(item.conversation_id)

    conversations.value = conversations.value.filter(
      (entry) => entry.conversation_id !== item.conversation_id,
    )

    offset.value = Math.max(0, offset.value - 1)

    if (item.conversation_id === props.currentConversationId) {
      emit('deleted', item.conversation_id)
    }
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : '删除会话失败'
  } finally {
    deletingId.value = null
  }
}

function refresh() {
  loadConversations(true)
}

defineExpose({ refresh })

onMounted(() => {
  loadConversations(true)
})
</script>

<template>
  <aside class="sidebar">
    <button class="new-chat-button" @click="emit('new')">
      <span>＋</span>
      新建对话
    </button>

    <div class="history-section">
      <div class="section-heading">
        <span>最近对话</span>
        <div class="heading-actions">
          <button
            class="refresh-button"
            title="刷新会话"
            aria-label="刷新会话"
            @click="refresh"
          >
            <AppIcon name="refresh" :size="14" />
          </button>

          <button
            class="refresh-button"
            title="收起侧边栏"
            aria-label="收起侧边栏"
            @click="emit('collapse')"
          >
            <AppIcon name="collapse-left" :size="14" />
          </button>
        </div>
      </div>

      <div v-if="loading && conversations.length === 0" class="empty-tip">
        正在加载...
      </div>

      <div v-else-if="errorMessage" class="empty-tip error">
        {{ errorMessage }}
        <button @click="refresh">重试</button>
      </div>

      <div
        v-else-if="conversations.length === 0"
        class="empty-tip"
      >
        暂无历史对话
      </div>

      <div v-else class="conversation-list">
        <div
          v-for="item in conversations"
          :key="item.conversation_id"
          class="conversation-item"
          :class="{
            selected: item.conversation_id === currentConversationId,
            editing: renamingId === item.conversation_id,
          }"
        >
          <template v-if="renamingId === item.conversation_id">
            <input
              :ref="setRenameInput"
              v-model="renameValue"
              class="rename-input"
              type="text"
              maxlength="200"
              :disabled="savingId === item.conversation_id"
              @click.stop
              @keydown.enter.prevent="submitRename(item)"
              @keydown.esc.prevent="cancelRename"
              @blur="submitRename(item)"
            />

            <span class="conversation-date">
              {{
                savingId === item.conversation_id
                  ? '保存中...'
                  : '回车保存 · Esc 取消'
              }}
            </span>
          </template>

          <template v-else>
            <div
              class="conversation-main"
              :title="item.title"
              @click="emit('select', item.conversation_id)"
            >
              <span class="conversation-title">
                {{ item.title || '新对话' }}
              </span>
              <span class="conversation-date">
                {{ formatDate(item.updated_at) }}
              </span>
            </div>

            <div class="conversation-actions">
              <button
                class="action-button"
                type="button"
                title="重命名"
                aria-label="重命名会话"
                @click.stop="startRename(item)"
              >
                <svg viewBox="0 0 20 20" aria-hidden="true">
                  <path
                    d="M4 13.6V16h2.4l7-7-2.4-2.4-7 7zM14.2 4.6l-1 1 2.4 2.4 1-1a1.1 1.1 0 000-1.6l-.8-.8a1.1 1.1 0 00-1.6 0z"
                    fill="currentColor"
                  />
                </svg>
              </button>

              <button
                class="action-button danger"
                type="button"
                title="删除"
                aria-label="删除会话"
                :disabled="deletingId === item.conversation_id"
                @click.stop="removeConversation(item)"
              >
                <svg viewBox="0 0 20 20" aria-hidden="true">
                  <path
                    d="M5.5 6.5h9M8.5 6.5V4.8h3v1.7M7 6.5l.5 8.2h5l.5-8.2"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="1.5"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
              </button>
            </div>
          </template>
        </div>

        <button
          v-if="hasMore"
          class="load-more"
          :disabled="loading"
          @click="loadConversations()"
        >
          {{ loading ? '加载中...' : '加载更多' }}
        </button>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  position: relative;
  z-index: 30;
  width: 250px;
  min-width: 250px;
  display: flex;
  flex-direction: column;
  background: var(--color-bg);
  color: var(--color-slate-700);
  border-right: 1px solid var(--color-border);
  padding: 20px 14px 16px;
  box-sizing: border-box;
}

.heading-actions {
  display: flex;
  align-items: center;
  gap: 2px;
}

.new-chat-button {
  width: 100%;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 11px;
  border: 0;
  border-radius: var(--radius-md);
  color: #fff;
  background: var(--color-primary);
  font-size: 14px;
  font-weight: 600;
  box-shadow: var(--shadow-primary-sm);
  transition:
    transform var(--transition-fast),
    box-shadow var(--transition-fast),
    filter var(--transition-fast);
}

.new-chat-button:hover {
  filter: brightness(1.06);
  transform: translateY(-1px);
  box-shadow: var(--shadow-primary);
}

.new-chat-button:active {
  transform: translateY(0);
}

.new-chat-button span {
  font-size: 16px;
  line-height: 1;
}

.history-section {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  margin-top: 20px;
}

.section-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 6px 10px;
  color: var(--color-text-subtle);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.4px;
}

.refresh-button {
  width: 24px;
  height: 24px;
  display: grid;
  place-items: center;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--color-text-subtle);
  font-size: 16px;
  line-height: 1;
  transition:
    color var(--transition-fast),
    background var(--transition-fast);
}

.refresh-button:hover {
  color: var(--color-primary);
  background: var(--color-primary-50);
}

.empty-tip {
  padding: 12px 8px;
  color: var(--color-text-subtle);
  font-size: 12px;
  line-height: 1.7;
}

.empty-tip button {
  display: block;
  margin-top: 6px;
  border: 0;
  background: transparent;
  color: var(--color-primary);
  font-weight: 600;
}

.empty-tip.error {
  color: var(--color-danger-600);
}

.conversation-list {
  display: grid;
  /* minmax(0, 1fr)：长标题是 nowrap，默认 min-width:auto 会把
     格子撑到内容宽度，导致整行溢出侧边栏、操作按钮跑到栏外 */
  grid-template-columns: minmax(0, 1fr);
  gap: 3px;
}

.conversation-item {
  position: relative;
  min-width: 0;
  border: 1px solid transparent;
  border-radius: var(--radius-md);
  padding: 9px 10px;
  transition: background var(--transition-fast);
}

.conversation-item:hover {
  background: var(--color-slate-100);
}

.conversation-item.selected {
  background: var(--color-primary-50);
  border-color: var(--color-primary-100);
}

.conversation-item.selected .conversation-title {
  color: var(--color-primary-700);
  font-weight: 600;
}

.conversation-main {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
  /* 右侧留出操作按钮的位置，避免 hover 时文字被遮住 */
  padding-right: 44px;
  cursor: pointer;
}

.conversation-title {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13.5px;
  color: var(--color-slate-700);
}

.conversation-date {
  color: var(--color-text-subtle);
  font-size: 11px;
}

.conversation-actions {
  position: absolute;
  top: 8px;
  right: 8px;
  display: flex;
  gap: 2px;
  opacity: 0;
  transition: opacity var(--transition-fast);
}

/* 当前会话常显操作，避免用户不知道这里可以改名/删除 */
.conversation-item.selected .conversation-actions {
  opacity: 0.9;
}

.conversation-item.selected:hover .conversation-actions {
  opacity: 1;
}

.conversation-item:hover .conversation-actions,
.conversation-item:focus-within .conversation-actions {
  opacity: 1;
}

.action-button {
  width: 22px;
  height: 22px;
  display: grid;
  place-items: center;
  padding: 0;
  border: 0;
  border-radius: var(--radius-sm);
  /* 透明底 + 深一档的图标色，在白底和浅紫选中底上都看得清 */
  background: transparent;
  color: var(--color-text-subtle);
  transition:
    background var(--transition-fast),
    color var(--transition-fast);
}

.action-button svg {
  width: 14px;
  height: 14px;
}

.action-button:hover {
  background: var(--color-primary-100);
  color: var(--color-primary-700);
}

.action-button.danger:hover {
  background: var(--color-danger-100);
  color: var(--color-danger-600);
}

.action-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.rename-input {
  width: 100%;
  padding: 6px 8px;
  border: 1px solid var(--color-primary-300);
  border-radius: var(--radius-sm);
  background: var(--color-bg);
  color: var(--color-slate-800);
  font-size: 13.5px;
  outline: none;
  box-sizing: border-box;
  box-shadow:
    0 0 0 2px var(--color-slate-50),
    0 0 0 4px var(--color-focus);
}

.conversation-item.editing {
  background: var(--color-bg);
  border: 1px solid var(--color-primary-200);
  padding: 8px 9px;
}

.load-more {
  width: 100%;
  padding: 10px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--color-primary);
  font-size: 12px;
  font-weight: 600;
  transition: background var(--transition-fast);
}

.load-more:hover {
  background: var(--color-primary-50);
}

.load-more:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* 窄屏：会话侧边栏改为抽屉，避免挤压聊天区 */
@media (max-width: 900px) {
  .sidebar {
    position: fixed;
    top: 0;
    bottom: 0;
    left: 0;
    z-index: 40;
    box-shadow: 0 12px 32px rgba(15, 23, 42, 0.16);
  }
}
</style>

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
            type="button"
            title="刷新会话"
            aria-label="刷新会话"
            @click="refresh"
          >
            <AppIcon name="refresh" :size="14" />
          </button>

          <button
            class="refresh-button mobile-close-button"
            type="button"
            title="关闭历史对话"
            aria-label="关闭历史对话"
            @click="emit('collapse')"
          >
            <AppIcon name="close" :size="14" />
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
  width: 100%;
  min-width: 266px;
  height: 100%;
  display: flex;
  flex-direction: column;
  border-radius: var(--radius-cards);
  background: var(--clay-card-bg);
  color: var(--color-text);
  padding: 20px 16px 16px;
  box-shadow: var(--clay-shadow-card);
  box-sizing: border-box;
}

.heading-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.new-chat-button {
  width: 100%;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 14px 20px;
  font-size: 15px;
  font-weight: 800;
}

.new-chat-button span {
  font-size: 18px;
  line-height: 1;
}

.history-section {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  margin-top: 22px;
  padding: 2px;
}

.section-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 8px 12px;
  color: var(--color-text-subtle);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.06em;
}

.refresh-button {
  width: 30px;
  height: 30px;
  display: grid;
  place-items: center;
  padding: 0;
  border-radius: 12px;
  background: var(--clay-btn-cream-bg);
  color: var(--color-text-muted);
  box-shadow: var(--clay-shadow-soft);
}

.refresh-button:hover {
  color: var(--color-text-strong);
  background: var(--clay-card-pink-bg);
  box-shadow: var(--clay-shadow-soft-hover);
}

.refresh-button.mobile-close-button {
  display: none;
}

.empty-tip {
  padding: 16px 12px;
  border-radius: 20px;
  background: var(--clay-input-bg);
  box-shadow: var(--clay-shadow-input);
  color: var(--color-text-subtle);
  font-size: 13px;
  line-height: 1.7;
  text-align: center;
}

.empty-tip button {
  display: inline-block;
  margin-top: 8px;
  padding: 6px 14px;
  border: 0;
  border-radius: var(--radius-buttons);
  background: var(--clay-btn-pink-bg);
  color: #ffffff;
  font-weight: 700;
  box-shadow: var(--clay-shadow-pink);
}

.empty-tip.error {
  background: var(--clay-card-peach-bg);
  color: var(--color-peach-ink);
  box-shadow: var(--clay-shadow-badge);
}

.conversation-list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  padding: 4px;
}

.conversation-item {
  position: relative;
  min-width: 0;
  border: 0;
  border-radius: 20px;
  padding: 12px 14px;
  background: rgba(255, 255, 255, 0.55);
  transition:
    background 260ms var(--clay-spring),
    box-shadow 260ms var(--clay-spring),
    transform 260ms var(--clay-spring);
}

.conversation-item:hover {
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
  transform: translateY(-2px);
}

.conversation-item.selected {
  background: var(--clay-card-lavender-bg);
  box-shadow:
    5px 5px 12px rgba(196, 181, 253, 0.35),
    -4px -4px 10px rgba(255, 255, 255, 0.85),
    inset 3px 3px 6px rgba(255, 255, 255, 0.72),
    inset -3px -3px 6px rgba(81, 53, 138, 0.1);
}

.conversation-item.selected .conversation-title {
  color: var(--color-lavender-ink);
  font-weight: 800;
}

.conversation-main {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
  padding-right: 52px;
  cursor: pointer;
}

.conversation-title {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 14px;
  font-weight: 700;
  color: var(--color-text-strong);
}

.conversation-date {
  color: var(--color-text-subtle);
  font-size: 12px;
  font-weight: 600;
}

.conversation-actions {
  position: absolute;
  top: 10px;
  right: 10px;
  display: flex;
  gap: 4px;
  opacity: 0;
  transition: opacity 220ms ease;
}

.conversation-item.selected .conversation-actions {
  opacity: 0.92;
}

.conversation-item.selected:hover .conversation-actions,
.conversation-item:hover .conversation-actions,
.conversation-item:focus-within .conversation-actions {
  opacity: 1;
}

.action-button {
  width: 26px;
  height: 26px;
  display: grid;
  place-items: center;
  padding: 0;
  border: 0;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.78);
  color: var(--color-text-muted);
  box-shadow: var(--clay-shadow-badge);
}

.action-button svg {
  width: 14px;
  height: 14px;
}

.action-button:hover {
  background: var(--clay-card-sky-bg);
  color: var(--color-sky-ink);
}

.action-button.danger:hover {
  background: var(--clay-card-peach-bg);
  color: var(--color-peach-ink);
}

.action-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.rename-input {
  width: 100%;
  padding: 10px 14px;
  border: 0;
  border-radius: var(--radius-inputs);
  background: var(--clay-input-bg);
  color: var(--color-text-strong);
  font-size: 14px;
  font-weight: 700;
  outline: none;
  box-sizing: border-box;
  box-shadow: var(--clay-shadow-input-focus);
}

.conversation-item.editing {
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
  padding: 10px;
}

.load-more {
  width: 100%;
  margin-top: 6px;
  padding: 10px 16px;
  border: 0;
  border-radius: var(--radius-buttons);
  background: var(--clay-btn-cream-bg);
  color: var(--color-text-strong);
  font-size: 13px;
  font-weight: 700;
  box-shadow: var(--clay-shadow-soft);
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring);
}

.load-more:hover:not(:disabled) {
  background: var(--clay-card-sky-bg);
  color: var(--color-sky-ink);
  transform: translateY(-2px);
  box-shadow: var(--clay-shadow-soft-hover);
}

.load-more:active:not(:disabled) {
  transform: scaleX(1.04) scaleY(0.92) translateY(3px);
}

.load-more:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* 窄屏抽屉由外层 .sidebar-shell 负责定位与滑入动画 */
@media (max-width: 900px) {
  .sidebar {
    min-width: 0;
    box-shadow: var(--clay-shadow-modal);
  }

  .refresh-button.mobile-close-button {
    display: grid;
  }
}
</style>

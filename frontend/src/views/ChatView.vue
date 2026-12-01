
<script setup lang="ts">
import AppIcon from '../components/AppIcon.vue'
import {
  computed,
  nextTick,
  onActivated,
  onDeactivated,
  onMounted,
  onUnmounted,
  ref,
  watch,
} from 'vue'
import { streamQuestion } from '../api/chat'
import type { Source, StreamEvent } from '../api/chat'
import {
  getConversations,
  getConversationHistory,
} from '../api/conversations'
import {
  getDocumentChunks,
  openDocumentFile,
  type ChunkItem,
} from '../api/documents'
import ConversationSidebar from '../components/ConversationSidebar.vue'
import {
  chatHasUnread,
  chatSidebarVisible,
  chatStreaming,
} from '../stores/uiState'

defineOptions({ name: 'ChatView' })

interface Message {
  id: number
  role: 'user' | 'assistant'
  content: string
  sources: Source[]
  loading?: boolean
  // 本次回答未检索到依据（后端确定性拒答）
  noEvidence?: boolean
  // 回答中出现但无法对应来源的引用编号
  invalidCitations?: number[]
}

interface CitationSegment {
  type: 'text' | 'citation'
  text: string
  citationIndex?: number
}

interface SelectedSource {
  messageId: number
  source: Source
  citationIndex: number
}

interface ContextChunk {
  chunk: ChunkItem
  role: 'prev' | 'match' | 'next'
}

const messages = ref<Message[]>([])
const inputText = ref('')
const sending = ref(false)
const conversationId = ref<string | null>(null)
const errorMessage = ref('')
const messageContainer = ref<HTMLElement | null>(null)

const sidebarRef = ref<InstanceType<typeof ConversationSidebar> | null>(null)
const selectedSource = ref<SelectedSource | null>(null)

const chunkContext = ref<ChunkItem[]>([])
const chunkContextLoading = ref(false)
const chunkContextError = ref('')
const chunkContextMatchIndex = ref(-1)

// 打开原始文件的状态
const openingFile = ref(false)
const fileMessage = ref('')

const loadingHistory = ref(false)

// 用于丢弃已被新选择覆盖的过时会话加载结果
let conversationRequestId = 0

let messageCounter = 0

const canSend = computed(() => {
  return inputText.value.trim().length > 0 && !sending.value
})

function scrollToBottom() {
  nextTick(() => {
    if (messageContainer.value) {
      messageContainer.value.scrollTop =
        messageContainer.value.scrollHeight
    }
  })
}

/**
 * 根据引用编号查找对应来源。
 * 优先使用 source.citation，例如 [1]；
 * 如果没有 citation，则按来源数组顺序匹配。
 */
function getSourceIndex(source: Source, index: number): number {
  const citation = source.citation?.match(/\[(\d+)\]/)

  if (citation) {
    return Number(citation[1])
  }

  return index + 1
}

function findSourceByCitation(
  sources: Source[],
  citationIndex: number,
): Source | undefined {
  return sources.find((source, index) => {
    return getSourceIndex(source, index) === citationIndex
  })
}

/**
 * 将回答拆分成普通文本和可点击的引用标记。
 */
function getCitationSegments(content: string): CitationSegment[] {
  const segments: CitationSegment[] = []
  const regex = /\[(\d+)\]/g

  let lastIndex = 0
  let match: RegExpExecArray | null

  while ((match = regex.exec(content)) !== null) {
    if (match.index > lastIndex) {
      segments.push({
        type: 'text',
        text: content.slice(lastIndex, match.index),
      })
    }

    segments.push({
      type: 'citation',
      text: match[0],
      citationIndex: Number(match[1]),
    })

    lastIndex = regex.lastIndex
  }

  if (lastIndex < content.length) {
    segments.push({
      type: 'text',
      text: content.slice(lastIndex),
    })
  }

  return segments
}

/**
 * 点击回答中的引用，打开对应原文。
 */
function openCitation(
  message: Message,
  citationIndex: number,
) {
  const source = findSourceByCitation(
    message.sources,
    citationIndex,
  )

  if (!source) {
    errorMessage.value =
      `没有找到引用 [${citationIndex}] 对应的来源。`

    return
  }

  errorMessage.value = ''

  selectedSource.value = {
    messageId: message.id,
    source,
    citationIndex,
  }

  loadChunkContext(source)

  nextTick(() => {
    const element = document.getElementById(
      `source-detail-${message.id}`,
    )

    element?.scrollIntoView({
      behavior: 'smooth',
      block: 'nearest',
    })
  })
}

/**
 * 点击来源卡片，打开原文详情。
 */
function openSource(
  message: Message,
  source: Source,
  index: number,
) {
  const citationIndex = getSourceIndex(source, index)

  selectedSource.value = {
    messageId: message.id,
    source,
    citationIndex,
  }

  loadChunkContext(source)
}

/**
 * 关闭原文详情。
 */
function closeSourceDetail() {
  selectedSource.value = null
  fileMessage.value = ''
  openingFile.value = false
}

/**
 * 打开命中的整份原始文件。
 *
 * 原始文件是否可用由后端判定（按 user_id 校验归属）；
 * 未保留时给出明确原因，而不是静默失败。
 */
async function openOriginalFile() {
  if (!selectedSource.value || openingFile.value) return

  const source = selectedSource.value.source

  if (!source.document_id) {
    fileMessage.value = '该来源缺少文档 ID，无法定位原始文件。'
    return
  }

  openingFile.value = true
  fileMessage.value = ''

  try {
    const version =
      typeof source.version === 'number' && source.version > 0
        ? source.version
        : null

    await openDocumentFile(source.document_id, {
      version,
      fileName: source.file_name || 'document',
    })
  } catch (error) {
    fileMessage.value =
      error instanceof Error ? error.message : '打开原始文件失败'
  } finally {
    openingFile.value = false
  }
}

/**
 * 命中片段的位置精度说明。
 *
 * exact：切分时按原文计算；reconstructed：由 Chunk 重建文本估算。
 */
function getPositionAccuracyHint(): string {
  if (chunkContextMatchIndex.value < 0) return ''

  const chunk = chunkContext.value[chunkContextMatchIndex.value]

  if (chunk?.position_accuracy === 'reconstructed') {
    return '该文档为历史数据，位置由片段文本重建估算'
  }

  return ''
}

/**
 * 清空命中片段的前后文状态。
 */
function resetChunkContext() {
  chunkContext.value = []
  chunkContextLoading.value = false
  chunkContextError.value = ''
  chunkContextMatchIndex.value = -1
  fileMessage.value = ''
  openingFile.value = false
}

/**
 * 在文档 Chunk 列表中定位命中片段。
 * 优先按 chunk_id，其次 chunk_index，最后按内容匹配（兼容旧来源数据）。
 */
function findChunkIndex(list: ChunkItem[], source: Source): number {
  if (source.chunk_id) {
    const byId = list.findIndex(
      (item) => item.chunk_id === source.chunk_id,
    )

    if (byId !== -1) return byId
  }

  if (typeof source.chunk_index === 'number') {
    const byIndex = list.findIndex(
      (item) => item.chunk_index === source.chunk_index,
    )

    if (byIndex !== -1) return byIndex
  }

  if (source.content) {
    const byContent = list.findIndex(
      (item) => item.content === source.content,
    )

    if (byContent !== -1) return byContent
  }

  return -1
}

/**
 * 兼容历史来源中的版本号可能为数字字符串。
 */
function normalizeVersion(value: Source['version']): number | null {
  if (typeof value === 'number' && Number.isFinite(value)) {
    return value
  }

  if (typeof value === 'string' && /^\d+$/.test(value)) {
    return Number(value)
  }

  return null
}

/**
 * 加载命中片段所在文档版本的 Chunk 列表，用于展示前后文。
 */
async function loadChunkContext(source: Source) {
  resetChunkContext()

  if (!source.document_id) {
    chunkContextError.value =
      '该来源缺少文档标识，无法加载前后文。'
    return
  }

  chunkContextLoading.value = true

  try {
    const version = normalizeVersion(source.version)

    const result = await getDocumentChunks(
      source.document_id,
      version,
    )

    const list = result.chunks || []
    const matchIndex = findChunkIndex(list, source)

    if (matchIndex === -1) {
      chunkContextError.value =
        '来源已不可用：该 Chunk 或所在文档版本可能已被删除。'
      return
    }

    chunkContext.value = list
    chunkContextMatchIndex.value = matchIndex
  } catch (error) {
    chunkContextError.value =
      error instanceof Error
        ? error.message
        : '加载 Chunk 前后文失败'
  } finally {
    chunkContextLoading.value = false
  }
}

/**
 * 命中片段及其前后各一个片段。
 */
const contextChunks = computed<ContextChunk[]>(() => {
  const list = chunkContext.value
  const match = chunkContextMatchIndex.value

  if (!list.length || match < 0) return []

  const start = Math.max(0, match - 1)
  const end = Math.min(list.length, match + 2)

  return list.slice(start, end).map((chunk, offset) => {
    const absolute = start + offset

    return {
      chunk,
      role:
        absolute === match
          ? 'match'
          : absolute < match
            ? 'prev'
            : 'next',
    }
  })
})

function formatChunkPosition(chunk: ChunkItem): string {
  const parts: string[] = []

  if (typeof chunk.page_number === 'number') {
    parts.push(`第 ${chunk.page_number} 页`)
  }

  if (typeof chunk.paragraph_index === 'number') {
    parts.push(`第 ${chunk.paragraph_index + 1} 段`)
  }

  if (
    typeof chunk.char_start === 'number' &&
    typeof chunk.char_end === 'number'
  ) {
    parts.push(`字符 ${chunk.char_start}–${chunk.char_end}`)
  }

  return parts.join(' · ')
}

function formatChunkIndex(chunk: ChunkItem): string {
  return typeof chunk.chunk_index === 'number'
    ? `#${chunk.chunk_index + 1}`
    : ''
}

function getFileTypeLabel(fileName?: string): string {
  if (!fileName) return '未知类型'

  const extension = fileName.split('.').pop()?.toLowerCase()

  if (!extension) return '未知类型'

  const labels: Record<string, string> = {
    pdf: 'PDF 文档',
    txt: '纯文本',
    md: 'Markdown',
    markdown: 'Markdown',
    doc: 'Word 文档',
    docx: 'Word 文档',
  }

  return labels[extension] || `${extension.toUpperCase()} 文件`
}

// 关闭详情或切换会话时，清空前后文，避免残留上一个来源的数据。
watch(selectedSource, (value) => {
  if (!value) {
    resetChunkContext()
  }
})

/**
 * 加载并切换历史会话。
 */
async function selectConversation(
  id: string,
  fromAutoLoad = false,
) {
  if (sending.value) return

  const requestId = ++conversationRequestId

  if (!fromAutoLoad) {
    loadingHistory.value = false
    if (narrowQuery.matches) {
      chatSidebarVisible.value = false
    }
  }

  errorMessage.value = ''
  selectedSource.value = null

  try {
    const history = await getConversationHistory(id)

    if (requestId !== conversationRequestId) return

    conversationId.value = history.conversation_id

    messages.value = (history.messages || []).map((item) => ({
      id: ++messageCounter,
      role: item.role,
      content: item.content,
      sources: item.sources || [],
      loading: false,
    }))

    scrollToBottom()
  } catch (error) {
    if (requestId !== conversationRequestId) return

    errorMessage.value =
      error instanceof Error ? error.message : '加载会话历史失败'
  }
}

/**
 * 打开智能问答时，默认加载最近一次对话。
 * 会话列表按 updated_at 倒序，第一条即最近会话。
 */
async function loadLatestConversation() {
  loadingHistory.value = true

  try {
    const result = await getConversations(1, 0)

    // 用户已手动新建或切换会话时，放弃本次自动加载
    if (!loadingHistory.value) return

    const latest = result.conversations?.[0]

    if (!latest) {
      loadingHistory.value = false
      return
    }

    await selectConversation(latest.conversation_id, true)
  } catch (error) {
    console.warn('加载最近一次对话失败：', error)
  } finally {
    loadingHistory.value = false
  }
}

const narrowQuery = window.matchMedia('(max-width: 900px)')

function handleNarrowChange(event: MediaQueryListEvent) {
  if (event.matches) {
    chatSidebarVisible.value = false
  }
}

let streamController: AbortController | null = null
let chatViewActive = false
let chatViewUnmounted = false
let skipNextActivated = false
let manualAbort = false

onMounted(() => {
  chatViewUnmounted = false
  chatViewActive = true
  chatHasUnread.value = false
  skipNextActivated = true

  if (narrowQuery.matches) {
    chatSidebarVisible.value = false
  }

  narrowQuery.addEventListener('change', handleNarrowChange)
  loadLatestConversation()
})

onActivated(() => {
  chatViewActive = true
  chatHasUnread.value = false

  if (skipNextActivated) {
    skipNextActivated = false
    return
  }

  scrollToBottom()
})

onDeactivated(() => {
  chatViewActive = false
})

onUnmounted(() => {
  chatViewUnmounted = true
  chatViewActive = false
  manualAbort = false
  streamController?.abort()
  streamController = null
  chatStreaming.value = false
  narrowQuery.removeEventListener('change', handleNarrowChange)
})

function handleStreamEvent(
  event: StreamEvent,
  assistantMessage: Message,
) {
  switch (event.type) {
    case 'conversation':
      if (typeof event.conversation_id === 'string') {
        conversationId.value = event.conversation_id
      }
      break

    case 'token':
      if (typeof event.content === 'string') {
        assistantMessage.content += event.content
        scrollToBottom()
      }
      break

    case 'done':
      if (typeof event.conversation_id === 'string') {
        conversationId.value = event.conversation_id
      }

      if (typeof event.answer === 'string') {
        assistantMessage.content = event.answer
      }

      if (Array.isArray(event.sources)) {
        assistantMessage.sources = event.sources as Source[]
      }

      assistantMessage.noEvidence = event.no_evidence === true

      assistantMessage.invalidCitations = Array.isArray(
        event.invalid_citations,
      )
        ? (event.invalid_citations as number[])
        : []

      assistantMessage.loading = false
      break

    case 'error':
      assistantMessage.loading = false

      assistantMessage.content =
        assistantMessage.content ||
        event.error?.message ||
        (typeof event.message === 'string' ? event.message : '') ||
        '回答生成失败，请稍后重试。'

      if (Array.isArray(event.sources)) {
        assistantMessage.sources = event.sources as Source[]
      }
      break

    default:
      if (typeof event.conversation_id === 'string') {
        conversationId.value = event.conversation_id
      }
  }
}

async function sendMessage() {
  const question = inputText.value.trim()

  if (!question || sending.value) return

  errorMessage.value = ''
  selectedSource.value = null
  inputText.value = ''
  sending.value = true
  chatStreaming.value = true
  chatHasUnread.value = false

  const userMessage: Message = {
    id: ++messageCounter,
    role: 'user',
    content: question,
    sources: [],
  }

  const assistantMessage: Message = {
    id: ++messageCounter,
    role: 'assistant',
    content: '',
    sources: [],
    loading: true,
  }

  messages.value.push(userMessage, assistantMessage)
  scrollToBottom()

  const activeController = new AbortController()
  streamController = activeController
  manualAbort = false
  let wasAborted = false

  try {
    await streamQuestion(
      {
        question,
        conversation_id: conversationId.value,
        top_k: 5,
      },
      (event) => {
        handleStreamEvent(event, assistantMessage)
      },
      activeController.signal,
    )

    assistantMessage.loading = false

    if (!assistantMessage.content) {
      assistantMessage.content = '暂时没有生成回答。'
    }
  } catch (error) {
    assistantMessage.loading = false

    if ((error as Error).name === 'AbortError') {
      wasAborted = true
      if (manualAbort && !assistantMessage.content) {
        assistantMessage.content = '已停止生成。'
      }
      return
    }

    const message =
      error instanceof Error
        ? error.message
        : '请求失败，请稍后重试。'

    if (!assistantMessage.content) {
      assistantMessage.content = message
    }

    errorMessage.value = message
  } finally {
    if (streamController === activeController) {
      streamController = null
    }

    const stoppedManually = manualAbort
    manualAbort = false
    sending.value = false
    chatStreaming.value = false

    if (!chatViewUnmounted && (!wasAborted || stoppedManually)) {
      if (!chatViewActive) {
        chatHasUnread.value = true
      } else {
        scrollToBottom()
      }

      sidebarRef.value?.refresh()
    }
  }
}

function stopStreaming() {
  if (!streamController) return
  manualAbort = true
  streamController.abort()
}

function handleEnter(event: KeyboardEvent) {
  if (event.shiftKey) return

  event.preventDefault()
  sendMessage()
}

function newConversation() {
  if (sending.value) return

  // 取消可能仍在进行的会话加载，避免覆盖新建的空白对话
  conversationRequestId++
  loadingHistory.value = false

  messages.value = []
  conversationId.value = null
  errorMessage.value = ''
  selectedSource.value = null

  if (narrowQuery.matches) {
    chatSidebarVisible.value = false
  }
}

function toggleChatSidebar() {
  chatSidebarVisible.value = !chatSidebarVisible.value
}

/**
 * 当前会话被删除后重置为空白对话。
 *
 * 侧边栏已拦截「生成中删除当前会话」，这里只需处理视图复位，
 * 避免继续向一个已不存在的会话发消息。
 */
function handleConversationDeleted(deletedId: string) {
  if (conversationId.value !== deletedId) return

  conversationRequestId++
  loadingHistory.value = false

  messages.value = []
  conversationId.value = null
  errorMessage.value = ''
  selectedSource.value = null
  chunkContext.value = []
  chunkContextError.value = ''
}

function formatScore(value?: number) {
  if (typeof value !== 'number') return '暂无'
  return `${(value * 100).toFixed(1)}%`
}

function formatPosition(source: Source): string {
  const parts: string[] = []

  if (typeof source.page_number === 'number') {
    parts.push(`第 ${source.page_number} 页`)
  }

  if (typeof source.section_path === 'string' && source.section_path.trim()) {
    parts.push(source.section_path.trim())
  }

  if (typeof source.paragraph_index === 'number') {
    parts.push(`第 ${source.paragraph_index + 1} 段`)
  }

  if (
    typeof source.char_start === 'number' &&
    typeof source.char_end === 'number'
  ) {
    parts.push(`字符 ${source.char_start}–${source.char_end}`)
  }

  return parts.join(' · ')
}

function getSelectedSourceTitle() {
  if (!selectedSource.value) return ''

  return (
    selectedSource.value.source.file_name ||
    '知识库文档'
  )
}

</script>

<template>
  <div class="chat-layout">
    <main class="main-panel">
      <header class="topbar">
        <div class="topbar-left">
          <!-- 常驻固定位置的历史对话开关：原地点击即可展开/收起，不跳动 -->
          <button
            class="sidebar-toggle-button"
            :class="{ active: chatSidebarVisible }"
            type="button"
            :title="chatSidebarVisible ? '收起历史对话' : '展开历史对话'"
            :aria-label="chatSidebarVisible ? '收起历史对话' : '展开历史对话'"
            :aria-expanded="chatSidebarVisible"
            aria-controls="chat-history-sidebar"
            @click="toggleChatSidebar"
          >
            <svg viewBox="0 0 24 24" class="sidebar-toggle-icon" aria-hidden="true">
              <rect
                x="3"
                y="4"
                width="18"
                height="16"
                rx="4.5"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              />
              <path
                v-if="chatSidebarVisible"
                d="M7.5 4.8h2.2v14.4H7.5a3.7 3.7 0 0 1-3.7-3.7V8.5a3.7 3.7 0 0 1 3.7-3.7z"
                fill="currentColor"
                opacity="0.28"
              />
              <path
                d="M9.5 4.5v15"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
              />
            </svg>
            <span class="sidebar-toggle-label">历史对话</span>
          </button>

          <span class="header-icon"><AppIcon name="chat" :size="20" /></span>

          <div>
            <div class="page-title">AI 知识问答</div>
            <div class="page-subtitle">
              基于你的知识库进行智能检索与回答
            </div>
          </div>
        </div>

        <div class="status-indicator">
          <span class="status-dot"></span>
          AI 服务
        </div>
      </header>

      <div class="content-wrap" :class="{ 'sidebar-collapsed': !chatSidebarVisible }">
        <!-- 窄屏抽屉打开时的遮罩：点击关闭 -->
        <div
          v-if="chatSidebarVisible"
          class="sidebar-backdrop"
          @click="chatSidebarVisible = false"
        ></div>

        <div
          id="chat-history-sidebar"
          class="sidebar-shell"
          :class="{ collapsed: !chatSidebarVisible }"
          :aria-hidden="!chatSidebarVisible"
        >
          <ConversationSidebar
            ref="sidebarRef"
            :current-conversation-id="conversationId"
            :busy="sending"
            @select="selectConversation"
            @new="newConversation"
            @collapse="chatSidebarVisible = false"
            @deleted="handleConversationDeleted"
          />
        </div>

        <!-- 桌面端侧栏接缝处的粘土拉手：就近随手收起/展开 -->
        <button
          class="sidebar-edge-handle"
          :class="{ collapsed: !chatSidebarVisible }"
          type="button"
          :title="chatSidebarVisible ? '收起历史对话' : '展开历史对话'"
          :aria-label="chatSidebarVisible ? '收起历史对话' : '展开历史对话'"
          :aria-expanded="chatSidebarVisible"
          aria-controls="chat-history-sidebar"
          @click="toggleChatSidebar"
        >
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <path
              d="M12.5 5.5L8 10l4.5 4.5"
              fill="none"
              stroke="currentColor"
              stroke-width="2.2"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </button>

        <div class="chat-body">
          <section ref="messageContainer" class="message-container">
        <div v-if="loadingHistory" class="history-loading">
          <span class="typing-dots">...</span>
          正在加载最近一次对话
        </div>

        <div v-else-if="messages.length === 0" class="welcome">
          <div class="welcome-icon">✦</div>

          <h1>你好，欢迎使用 KnowledgeMate</h1>

          <p>
            向我提问，我会从你的知识库中检索相关内容，
            并结合检索结果生成回答。
          </p>

          <div class="suggestion-list">
            <button
              @click="inputText = '请介绍一下知识库中的主要内容'"
            >
              <span>⌕</span>
              请介绍一下知识库中的主要内容
            </button>

            <button
              @click="inputText = '总结知识库中最重要的几个观点'"
            >
              <span>✧</span>
              总结知识库中最重要的几个观点
            </button>
          </div>
        </div>

        <div
          v-for="message in messages"
          :key="message.id"
          class="message-row"
          :class="message.role"
        >
          <div class="message-avatar">
            {{ message.role === 'user' ? 'U' : 'K' }}
          </div>

          <div class="message-body">
            <div class="message-role">
              {{ message.role === 'user' ? '你' : 'KnowledgeMate' }}
            </div>

            <div class="message-content">
              <template v-if="message.content">
                <template
                  v-for="(segment, segmentIndex) in getCitationSegments(message.content)"
                  :key="`${message.id}-${segmentIndex}`"
                >
                  <button
                    v-if="
                      segment.type === 'citation' &&
                      message.role === 'assistant' &&
                      findSourceByCitation(
                        message.sources,
                        segment.citationIndex || 0,
                      )
                    "
                    class="citation-link"
                    type="button"
                    @click="
                      openCitation(
                        message,
                        segment.citationIndex || 0,
                      )
                    "
                  >
                    {{ segment.text }}
                  </button>

                  <span
                    v-else
                    :class="{
                      'citation-unavailable':
                        segment.type === 'citation' &&
                        message.role === 'assistant',
                    }"
                  >
                    {{ segment.text }}
                  </span>
                </template>
              </template>

              <span v-else-if="message.loading" class="thinking">
                正在检索知识库并生成回答
                <span class="typing-dots">...</span>
              </span>

              <span v-else>暂无内容</span>
            </div>

            <div
              v-if="message.role === 'assistant' && message.noEvidence"
              class="evidence-notice"
            >
              <span class="evidence-notice-icon">i</span>
              本条回答未在知识库中检索到可引用的依据，因此没有生成推测性内容。
            </div>

            <div
              v-else-if="
                message.role === 'assistant' &&
                message.invalidCitations &&
                message.invalidCitations.length
              "
              class="evidence-warning"
            >
              回答生成时出现了无法对应来源的引用编号
              {{ message.invalidCitations.join('、') }}
              ，已自动从最终内容中移除。
            </div>

            <div
              v-if="message.role === 'assistant' && message.sources.length"
              class="sources-panel"
            >
              <details>
                <summary>
                  查看引用来源（{{ message.sources.length }}）
                </summary>

                <div
                  v-for="(source, index) in message.sources"
                  :key="source.chunk_id || source.document_id || index"
                  class="source-card"
                  :class="{
                    'source-card-active':
                      selectedSource?.messageId === message.id &&
                      selectedSource?.source === source,
                  }"
                >
                  <div class="source-heading">
                    <strong>
                      {{ source.citation || `[${index + 1}]` }}
                      {{ source.file_name || '知识库文档' }}
                    </strong>

                    <span class="source-score">
                      相似度 {{ formatScore(source.similarity) }}
                    </span>
                  </div>

                  <div class="source-content">
                    {{ source.content || '暂无片段内容' }}
                  </div>

                  <div class="source-meta">
                    <span v-if="source.document_id">
                      文档 ID：{{ source.document_id }}
                    </span>

                    <span v-if="source.version !== undefined">
                      版本：{{ source.version }}
                    </span>

                    <span v-if="source.chunk_id">
                      Chunk ID：{{ source.chunk_id }}
                    </span>

                    <span v-if="formatPosition(source)">
                      位置：{{ formatPosition(source) }}
                    </span>

                    <span v-if="source.rerank_rank">
                      重排名次：{{ source.rerank_rank }}
                    </span>
                  </div>

                  <button
                    class="source-open-button"
                    type="button"
                    @click="openSource(message, source, index)"
                  >
                    查看原文详情
                    <span>→</span>
                  </button>
                </div>
              </details>
            </div>

            <div
              v-if="
                selectedSource &&
                selectedSource.messageId === message.id
              "
              :id="`source-detail-${message.id}`"
              class="source-detail"
            >
              <div class="source-detail-header">
                <div>
                  <div class="source-detail-label">
                    引用原文 · {{ selectedSource.citationIndex }}
                  </div>

                  <div class="source-detail-title">
                    {{ getSelectedSourceTitle() }}
                  </div>
                </div>

                <div class="source-detail-actions">
                  <button
                    class="open-file-button"
                    type="button"
                    :disabled="openingFile || !selectedSource.source.document_id"
                    @click="openOriginalFile"
                  >
                    {{ openingFile ? '打开中...' : '打开原文' }}
                  </button>

                  <button
                    class="source-close-button"
                    type="button"
                    aria-label="关闭原文详情"
                    @click="closeSourceDetail"
                  >
                    ×
                  </button>
                </div>
              </div>

              <div class="source-detail-meta">
                <span v-if="selectedSource.source.document_id">
                  文档 ID：{{ selectedSource.source.document_id }}
                </span>

                <span v-if="selectedSource.source.version !== undefined">
                  版本：{{ selectedSource.source.version }}
                </span>

                <span>
                  类型：{{ getFileTypeLabel(selectedSource.source.file_name) }}
                </span>

                <span v-if="selectedSource.source.chunk_id">
                  Chunk ID：{{ selectedSource.source.chunk_id }}
                </span>

                <span v-if="formatPosition(selectedSource.source)">
                  位置：{{ formatPosition(selectedSource.source) }}
                </span>

                <span
                  v-if="getPositionAccuracyHint()"
                  class="position-hint"
                >
                  {{ getPositionAccuracyHint() }}
                </span>

                <span>
                  相似度：{{ formatScore(selectedSource.source.similarity) }}
                </span>
              </div>

              <div v-if="chunkContextLoading" class="context-status">
                正在加载命中片段的前后文...
              </div>

              <div
                v-else-if="chunkContextError"
                class="context-status error"
              >
                <div>{{ chunkContextError }}</div>

                <div class="context-fallback">
                  {{ selectedSource.source.content || '暂无原文内容' }}
                </div>
              </div>

              <div v-else-if="contextChunks.length" class="context-list">
                <div
                  v-for="item in contextChunks"
                  :key="item.chunk.chunk_id || item.chunk.chunk_index || item.role"
                  class="context-chunk"
                  :class="item.role"
                >
                  <div class="context-chunk-head">
                    <span class="context-role">
                      {{
                        item.role === 'match'
                          ? '命中片段'
                          : item.role === 'prev'
                            ? '上文'
                            : '下文'
                      }}
                    </span>

                    <span
                      v-if="formatChunkIndex(item.chunk)"
                      class="context-index"
                    >
                      {{ formatChunkIndex(item.chunk) }}
                    </span>

                    <span
                      v-if="formatChunkPosition(item.chunk)"
                      class="context-pos"
                    >
                      {{ formatChunkPosition(item.chunk) }}
                    </span>
                  </div>

                  <div class="context-chunk-body">
                    {{ item.chunk.content || '暂无片段内容' }}
                  </div>
                </div>
              </div>

              <div v-else class="source-detail-content">
                {{ selectedSource.source.content || '暂无原文内容' }}
              </div>

              <div v-if="fileMessage" class="file-message">
                {{ fileMessage }}
              </div>

              <div class="source-detail-footer">
                当前展示的是命中片段及其相邻上下文，不代表整份文档的全部内容。「打开原文」会按你的权限校验后打开该版本保留的原始文件；若提示未保留，说明该文档入库时尚未启用文件保留，重新上传即可。
              </div>
            </div>
          </div>
        </div>
      </section>

      <div v-if="errorMessage" class="error-banner">
        {{ errorMessage }}
      </div>

      <footer class="input-area">
        <div class="input-box">
          <textarea
            v-model="inputText"
            placeholder="输入你的问题，按 Enter 发送，Shift + Enter 换行"
            rows="2"
            :disabled="sending"
            @keydown.enter="handleEnter"
          />

          <button
            v-if="sending"
            class="stop-button"
            type="button"
            @click="stopStreaming"
          >
            停止
          </button>

          <button
            v-else
            class="send-button"
            :disabled="!canSend"
            @click="sendMessage"
          >
            发送 ↑
          </button>
        </div>

        <div class="input-hint">
          AI 回答基于检索到的知识库内容，请结合引用来源核实重要信息。
        </div>
      </footer>
        </div>
      </div>
    </main>
  </div>
</template>

<style scoped>
.chat-layout {
  display: flex;
  flex: 1;
  min-height: 0;
  width: 100%;
  height: 100%;
  overflow: visible;
  background: transparent;
  color: var(--color-text);
}

.main-panel {
  min-width: 0;
  min-height: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

/* 横栏下方区域：左侧粘土会话卡 + 中间粘土拉手 + 右侧粘土问答主体 */
.content-wrap {
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: stretch;
  gap: 0;
}

.sidebar-shell {
  width: 266px;
  flex-shrink: 0;
  display: flex;
  align-items: stretch;
  opacity: 1;
  transform: translateX(0);
  transition:
    width 320ms var(--clay-spring),
    opacity 220ms ease,
    transform 320ms var(--clay-spring);
}

.sidebar-shell.collapsed {
  width: 0;
  opacity: 0;
  transform: translateX(-16px);
  overflow: hidden;
  pointer-events: none;
}

/* 桌面端侧边栏接缝粘土拉手 */
.sidebar-edge-handle {
  flex-shrink: 0;
  align-self: center;
  width: 22px;
  height: 60px;
  margin: 0 8px;
  padding: 0;
  display: grid;
  place-items: center;
  border: 0;
  border-radius: var(--radius-full);
  background: var(--clay-card-white-bg);
  color: var(--color-text-muted);
  box-shadow: var(--clay-shadow-soft);
  transition:
    transform 300ms var(--clay-spring),
    background 260ms ease,
    color 220ms ease,
    box-shadow 300ms var(--clay-spring),
    margin 300ms var(--clay-spring);
}

.sidebar-edge-handle.collapsed {
  margin-left: 0;
  margin-right: 12px;
  background: var(--clay-card-lavender-bg);
  color: var(--color-lavender-ink);
}

.sidebar-edge-handle svg {
  width: 15px;
  height: 15px;
  transition: transform 320ms var(--clay-spring);
}

.sidebar-edge-handle.collapsed svg {
  transform: rotate(180deg);
}

.sidebar-edge-handle:hover {
  background: var(--clay-card-pink-bg);
  color: var(--color-text-strong);
  transform: scaleY(1.08);
  box-shadow: var(--clay-shadow-soft-hover);
}

.sidebar-edge-handle:active {
  transform: scaleX(1.12) scaleY(0.9);
  box-shadow: var(--clay-shadow-soft-pressed);
}

.sidebar-backdrop {
  display: none;
}

@media (max-width: 900px) {
  .sidebar-shell {
    position: fixed;
    top: 12px;
    bottom: 12px;
    left: 12px;
    z-index: 45;
    width: 272px;
    max-width: calc(100vw - 32px);
    transform: translateX(0);
  }

  .sidebar-shell.collapsed {
    width: 272px;
    transform: translateX(calc(-100% - 24px));
  }

  .sidebar-edge-handle {
    display: none;
  }

  .sidebar-backdrop {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 35;
    background: rgba(124, 63, 88, 0.22);
    backdrop-filter: blur(4px);
    animation: fade-in 0.2s ease;
  }
}

/* 问答主体：大圆角奶油粘土容器 */
.chat-body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  border-radius: var(--radius-cards);
  background: var(--clay-card-bg);
  box-shadow: var(--clay-shadow-card);
  overflow: hidden;
}

.topbar {
  min-height: 74px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 14px 26px;
  border-radius: var(--radius-cards);
  background: var(--clay-card-bg);
  box-shadow: var(--clay-shadow-card);
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
}

.header-icon {
  flex-shrink: 0;
}

/* 常驻固定位置的历史对话开关胶囊按钮 */
.sidebar-toggle-button {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 40px;
  padding: 0 15px;
  border: 0;
  border-radius: var(--radius-buttons);
  background: var(--clay-btn-cream-bg);
  color: var(--color-text-strong);
  font-size: 13.5px;
  font-weight: 800;
  white-space: nowrap;
  box-shadow: var(--clay-shadow-soft);
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring),
    background 260ms ease,
    color 220ms ease;
}

.sidebar-toggle-button.active {
  background: var(--clay-card-lavender-bg);
  color: var(--color-lavender-ink);
  box-shadow:
    5px 5px 12px rgba(196, 181, 253, 0.42),
    -4px -4px 10px rgba(255, 255, 255, 0.85),
    inset 3px 3px 6px rgba(255, 255, 255, 0.72),
    inset -3px -3px 6px rgba(81, 53, 138, 0.12);
}

.sidebar-toggle-icon {
  width: 18px;
  height: 18px;
  flex-shrink: 0;
}

.sidebar-toggle-button:hover {
  background: var(--clay-card-pink-bg);
  color: var(--color-text-strong);
  transform: translateY(-2px);
  box-shadow: var(--clay-shadow-soft-hover);
}

.sidebar-toggle-button:active {
  transform: scaleX(1.05) scaleY(0.9) translateY(3px);
  box-shadow: var(--clay-shadow-soft-pressed);
}

@media (max-width: 640px) {
  .sidebar-toggle-button {
    width: 40px;
    padding: 0;
    justify-content: center;
  }

  .sidebar-toggle-label {
    display: none;
  }
}

.page-title {
  font-size: 22px;
  font-weight: 800;
  letter-spacing: -0.01em;
  color: var(--color-amber-strong);
  line-height: 1.2;
}

.page-subtitle {
  color: var(--color-text-muted);
  font-size: 13.5px;
  font-weight: 600;
  margin-top: 3px;
}

/* 薄荷粘土状态徽标 */
.status-indicator {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 7px 16px;
  border-radius: var(--radius-full);
  background: var(--color-mint);
  color: var(--color-mint-ink);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.04em;
  box-shadow: var(--clay-shadow-badge);
}

.status-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: #10b981;
  box-shadow: 0 0 0 3px rgba(255, 255, 255, 0.7);
}

.message-container {
  flex: 1;
  overflow-y: auto;
  padding: 32px max(7%, 24px);
}

.history-loading {
  margin: 14vh auto 0;
  display: inline-block;
  width: 100%;
  text-align: center;
  color: var(--color-text-muted);
  font-size: 15px;
  font-weight: 700;
}

/* 欢迎 Hero 容器：48px 圆角 */
.welcome {
  max-width: 640px;
  margin: 6vh auto 0;
  padding: 40px 36px;
  border-radius: var(--radius-hero-panels);
  background: linear-gradient(145deg, #ffffff 0%, #fff7e2 60%, #fdeaf4 100%);
  box-shadow: var(--clay-shadow-card);
  text-align: center;
  animation: clay-pop 420ms var(--clay-spring);
}

.welcome-icon {
  width: 72px;
  height: 72px;
  display: grid;
  place-items: center;
  margin: 0 auto 22px;
  border-radius: 26px;
  background: var(--clay-btn-pink-bg);
  color: #ffffff;
  font-size: 32px;
  box-shadow: var(--clay-shadow-pink);
  transform: rotate(2deg);
}

.welcome h1 {
  font-size: 28px;
  font-weight: 800;
  color: var(--color-amber-strong);
  letter-spacing: -0.01em;
}

.welcome p {
  margin: 14px auto 28px;
  color: var(--color-text-muted);
  line-height: 1.7;
  font-size: 15px;
  font-weight: 600;
}

.suggestion-list {
  display: grid;
  gap: 16px;
}

.suggestion-list button {
  padding: 16px 22px;
  border: 0;
  border-radius: var(--radius-buttons);
  background: var(--clay-card-white-bg);
  color: var(--color-text-strong);
  font-size: 15px;
  font-weight: 700;
  text-align: left;
  box-shadow: var(--clay-shadow-soft);
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring),
    background 280ms ease;
}

.suggestion-list button:hover {
  background: var(--clay-card-sky-bg);
  color: var(--color-sky-ink);
  box-shadow: var(--clay-shadow-soft-hover);
  transform: translateY(-4px);
}

.suggestion-list button:active {
  transform: scaleX(1.04) scaleY(0.92) translateY(4px);
  box-shadow: var(--clay-shadow-soft-pressed);
}

.suggestion-list button span {
  display: inline-grid;
  place-items: center;
  width: 28px;
  height: 28px;
  margin-right: 12px;
  border-radius: 10px;
  background: var(--color-sky);
  color: var(--color-sky-ink);
  box-shadow: var(--clay-shadow-badge);
  font-weight: 800;
}

.message-row {
  display: flex;
  gap: 16px;
  max-width: 900px;
  margin: 0 auto 28px;
  animation: slide-up 300ms var(--clay-spring);
}

.message-row.user {
  flex-direction: row-reverse;
}

.message-avatar {
  width: 42px;
  height: 42px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 18px;
  background: var(--clay-btn-lavender-bg);
  color: #ffffff;
  font-size: 16px;
  font-weight: 800;
  text-shadow: 0 1px 2px rgba(81, 53, 138, 0.22);
  box-shadow:
    5px 5px 12px rgba(196, 181, 253, 0.5),
    -4px -4px 10px rgba(255, 255, 255, 0.85),
    inset 3px 3px 6px rgba(255, 255, 255, 0.45),
    inset -3px -3px 6px rgba(81, 53, 138, 0.2);
}

.message-row.user .message-avatar {
  background: var(--clay-btn-pink-bg);
  text-shadow: 0 1px 2px rgba(124, 63, 88, 0.25);
  box-shadow: var(--clay-shadow-pink);
}

.message-body {
  min-width: 0;
  max-width: 85%;
}

.message-role {
  color: var(--color-text-subtle);
  font-size: 13px;
  font-weight: 700;
  margin-bottom: 8px;
  padding: 0 6px;
}

.message-row.user .message-role {
  text-align: right;
}

.message-content {
  padding: 18px 22px;
  border-radius: 28px;
  border: 0;
  background: var(--clay-card-white-bg);
  color: var(--color-text-strong);
  font-size: 15px;
  line-height: 1.8;
  box-shadow: var(--clay-shadow-soft);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.message-row.user .message-content {
  background: var(--clay-btn-pink-bg);
  color: #ffffff;
  font-weight: 600;
  text-shadow: 0 1px 2px rgba(124, 63, 88, 0.18);
  box-shadow: var(--clay-shadow-pink);
}

.thinking {
  color: var(--color-lavender-ink);
  font-weight: 700;
}

.typing-dots {
  animation: blink 1s infinite;
}

/* 回答中的引用标记：天蓝粘土糖果徽标 */
.citation-link {
  display: inline-flex;
  align-items: center;
  margin: 0 3px;
  padding: 2px 9px;
  border: 0;
  border-radius: var(--radius-full);
  background: var(--color-sky);
  color: var(--color-sky-ink);
  font-size: 12px;
  font-weight: 800;
  cursor: pointer;
  vertical-align: baseline;
  box-shadow: var(--clay-shadow-badge);
  transition:
    transform 260ms var(--clay-spring),
    background 240ms ease,
    color 240ms ease;
}

.citation-link:hover {
  background: var(--clay-btn-pink-bg);
  color: #ffffff;
  transform: translateY(-2px);
}

.citation-link:active {
  transform: scaleX(1.06) scaleY(0.9) translateY(2px);
}

.citation-unavailable {
  color: var(--color-text-subtle);
  font-size: 12px;
  font-weight: 700;
}

/* 依据说明 */
.evidence-notice,
.evidence-warning {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-top: 14px;
  padding: 12px 16px;
  border: 0;
  border-radius: 20px;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.65;
  box-shadow: var(--clay-shadow-badge);
}

.evidence-notice {
  background: var(--clay-card-sky-bg);
  color: var(--color-sky-ink);
}

.evidence-warning {
  background: var(--clay-card-lemon-bg);
  color: var(--color-lemon-ink);
}

.evidence-notice-icon {
  flex-shrink: 0;
  width: 20px;
  height: 20px;
  margin-top: 1px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: var(--color-sky);
  color: var(--color-sky-ink);
  font-size: 12px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

/* 引用来源列表 */
.sources-panel {
  margin-top: 14px;
  font-size: 13.5px;
}

.sources-panel details {
  border: 0;
  border-radius: 24px;
  background: var(--clay-card-lavender-bg);
  padding: 16px 20px;
  box-shadow: var(--clay-shadow-soft);
}

.sources-panel summary {
  cursor: pointer;
  color: var(--color-lavender-ink);
  font-weight: 800;
}

.source-card {
  margin-top: 14px;
  padding: 16px 18px;
  border: 0;
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.8);
  box-shadow: var(--clay-shadow-badge);
  transition: transform 280ms var(--clay-spring), background 240ms ease;
}

.source-card:hover {
  transform: translateY(-2px);
}

.source-card-active {
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
}

.source-heading {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  color: var(--color-text-strong);
}

.source-score {
  padding: 4px 12px;
  border-radius: var(--radius-full);
  background: var(--color-mint);
  color: var(--color-mint-ink);
  font-size: 12px;
  font-weight: 700;
  box-shadow: var(--clay-shadow-badge);
}

.source-content {
  margin-top: 10px;
  color: var(--color-text);
  line-height: 1.7;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.source-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  margin-top: 10px;
  color: var(--color-text-subtle);
  font-size: 12px;
  font-weight: 600;
}

.source-open-button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-top: 12px;
  padding: 8px 16px;
  border: 0;
  border-radius: var(--radius-buttons);
  background: var(--clay-btn-sky-bg);
  color: var(--color-sky-ink);
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  box-shadow: var(--clay-shadow-soft);
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring);
}

.source-open-button:hover {
  transform: translateY(-2px);
  box-shadow: var(--clay-shadow-soft-hover);
}

.source-open-button:active {
  transform: scaleX(1.04) scaleY(0.92) translateY(3px);
}

/* 原文详情：粉彩粘土卡片 */
.source-detail {
  margin-top: 16px;
  padding: 22px 24px;
  border: 0;
  border-radius: 28px;
  background: var(--clay-card-sky-bg);
  box-shadow: var(--clay-shadow-card);
  animation: slide-up 300ms var(--clay-spring);
}

.source-detail-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
}

.source-detail-label {
  display: inline-block;
  padding: 4px 12px;
  border-radius: var(--radius-full);
  background: var(--color-lavender);
  color: var(--color-lavender-ink);
  font-size: 12px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

.source-detail-title {
  margin-top: 8px;
  color: var(--color-amber-strong);
  font-size: 16px;
  font-weight: 800;
  overflow-wrap: anywhere;
}

.source-close-button {
  width: 34px;
  height: 34px;
  flex-shrink: 0;
  border: 0;
  border-radius: 14px;
  background: var(--clay-card-white-bg);
  color: var(--color-text-strong);
  font-size: 20px;
  font-weight: 800;
  line-height: 1;
  cursor: pointer;
  box-shadow: var(--clay-shadow-soft);
  transition: transform 280ms var(--clay-spring), background 240ms ease;
}

.source-close-button:hover {
  background: var(--clay-card-peach-bg);
  color: var(--color-peach-ink);
  transform: translateY(-2px);
}

.source-detail-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.open-file-button {
  padding: 8px 16px;
  background: var(--clay-btn-cream-bg);
  color: var(--color-sky-ink);
  font-size: 13px;
  box-shadow: var(--clay-shadow-soft);
}

.open-file-button:hover:not(:disabled) {
  background: #ffffff;
  box-shadow: var(--clay-shadow-soft-hover);
}

.open-file-button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.position-hint {
  color: var(--color-lemon-ink);
  font-weight: 700;
}

.file-message {
  margin-top: 12px;
  padding: 12px 16px;
  border-radius: 18px;
  background: var(--clay-card-lemon-bg);
  color: var(--color-lemon-ink);
  font-size: 13px;
  font-weight: 600;
  line-height: 1.6;
  box-shadow: var(--clay-shadow-badge);
  overflow-wrap: anywhere;
}

.source-detail-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  margin-top: 14px;
  color: var(--color-sky-ink);
  font-size: 12px;
  font-weight: 600;
  opacity: 0.85;
  overflow-wrap: anywhere;
}

.source-detail-content {
  margin-top: 16px;
  padding: 18px;
  border: 0;
  border-radius: 20px;
  background: var(--clay-card-white-bg);
  color: var(--color-text-strong);
  font-size: 14px;
  line-height: 1.85;
  box-shadow: var(--clay-shadow-soft);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.context-status {
  margin-top: 16px;
  padding: 14px 18px;
  border: 0;
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.85);
  color: var(--color-text-muted);
  font-size: 13px;
  font-weight: 600;
  line-height: 1.7;
  box-shadow: var(--clay-shadow-badge);
}

.context-status.error {
  background: var(--clay-card-peach-bg);
  color: var(--color-peach-ink);
}

.context-fallback {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 2px dashed rgba(155, 34, 66, 0.2);
  color: var(--color-text-strong);
  font-size: 13.5px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.context-list {
  display: grid;
  gap: 14px;
  margin-top: 16px;
}

.context-chunk {
  padding: 16px 18px;
  border: 0;
  border-radius: 22px;
  background: rgba(255, 255, 255, 0.85);
  box-shadow: var(--clay-shadow-soft);
}

.context-chunk.match {
  background: var(--clay-card-mint-bg);
  box-shadow:
    6px 6px 14px rgba(15, 95, 72, 0.1),
    -4px -4px 12px rgba(255, 255, 255, 0.85),
    inset 3px 3px 7px rgba(255, 255, 255, 0.72),
    inset -3px -3px 6px rgba(15, 95, 72, 0.1);
}

.context-chunk.prev,
.context-chunk.next {
  opacity: 0.9;
}

.context-chunk-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}

.context-role {
  padding: 4px 12px;
  border-radius: var(--radius-full);
  background: var(--color-cream);
  color: var(--color-amber-strong);
  font-size: 12px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

.context-chunk.match .context-role {
  background: var(--color-mint);
  color: var(--color-mint-ink);
}

.context-index {
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 700;
}

.context-pos {
  color: var(--color-text-subtle);
  font-size: 12px;
  font-weight: 600;
}

.context-chunk-body {
  color: var(--color-text-strong);
  font-size: 14px;
  line-height: 1.85;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.source-detail-footer {
  margin-top: 14px;
  color: var(--color-sky-ink);
  opacity: 0.78;
  font-size: 12px;
  line-height: 1.6;
}

.error-banner {
  margin: 0 7% 12px;
  padding: 14px 18px;
  border: 0;
  border-radius: 22px;
  background: var(--clay-card-peach-bg);
  color: var(--color-peach-ink);
  font-size: 14px;
  font-weight: 700;
  box-shadow: var(--clay-shadow-badge);
}

.input-area {
  flex-shrink: 0;
  padding: 18px max(7%, 24px) 22px;
  background: linear-gradient(180deg, rgba(255, 250, 236, 0.25) 0%, rgba(255, 248, 226, 0.92) 45%);
}

/* 凹陷粘土输入框容器 */
.input-box {
  display: flex;
  align-items: flex-end;
  gap: 14px;
  max-width: 900px;
  margin: 0 auto;
  padding: 12px 14px 12px 20px;
  border: 0;
  border-radius: 26px;
  background: var(--clay-input-bg);
  box-shadow: var(--clay-shadow-input);
  transition:
    box-shadow 300ms var(--clay-spring),
    background 260ms ease;
}

.input-box:focus-within {
  background: #ffffff;
  box-shadow: var(--clay-shadow-input-focus);
}

.input-box textarea {
  flex: 1;
  min-width: 0;
  resize: none;
  border: 0;
  outline: none;
  background: transparent;
  color: var(--color-text-strong);
  font-family: inherit;
  font-size: 15px;
  font-weight: 600;
  line-height: 1.6;
  padding: 6px 0;
}

.input-box textarea::placeholder {
  color: var(--color-text-subtle);
  font-weight: 400;
}

.send-button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 13px 26px;
  font-size: 15px;
  font-weight: 800;
}

.stop-button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 13px 24px;
  border: 0;
  border-radius: var(--radius-buttons);
  background: var(--clay-btn-danger-bg);
  color: #ffffff;
  font-size: 15px;
  font-weight: 800;
  cursor: pointer;
  text-shadow: 0 1px 2px rgba(155, 34, 66, 0.22);
  box-shadow: var(--clay-shadow-danger);
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring);
}

.stop-button:hover {
  transform: translateY(-2px);
}

.stop-button:active {
  transform: scaleX(1.04) scaleY(0.94) translateY(2px);
}

.send-button:disabled {
  opacity: 0.5;
  box-shadow: var(--clay-shadow-badge);
  cursor: not-allowed;
}

.input-hint {
  max-width: 900px;
  margin: 12px auto 0;
  color: var(--color-text-subtle);
  font-size: 12px;
  font-weight: 600;
  text-align: center;
}

@media (max-width: 760px) {
  .main-panel {
    gap: 12px;
  }

  .topbar {
    padding: 12px 18px;
    border-radius: 24px;
  }

  .message-container {
    padding: 20px 14px;
  }

  .message-body {
    max-width: 90%;
  }

  .input-area {
    padding: 14px;
  }

  .source-detail {
    padding: 16px;
  }

  .context-chunk {
    padding: 12px 14px;
  }

  .welcome {
    margin-top: 3vh;
    padding: 28px 20px;
    border-radius: 32px;
  }

  .welcome h1 {
    font-size: 22px;
  }
}
</style>


<script setup lang="ts">
import AppIcon from '../components/AppIcon.vue'
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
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
import { chatSidebarVisible } from '../stores/uiState'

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

onMounted(() => {
  if (narrowQuery.matches) {
    chatSidebarVisible.value = false
  }

  narrowQuery.addEventListener('change', handleNarrowChange)
  loadLatestConversation()
})

onUnmounted(() => {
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
    )

    assistantMessage.loading = false

    if (!assistantMessage.content) {
      assistantMessage.content = '暂时没有生成回答。'
    }
  } catch (error) {
    assistantMessage.loading = false

    const message =
      error instanceof Error
        ? error.message
        : '请求失败，请稍后重试。'

    if (!assistantMessage.content) {
      assistantMessage.content = message
    }

    errorMessage.value = message
  } finally {
    sending.value = false
    scrollToBottom()

    sidebarRef.value?.refresh()
  }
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
          <!-- 会话侧边栏收起时，在页面左上角提供展开入口 -->
          <button
            v-if="!chatSidebarVisible"
            class="expand-sidebar-button"
            type="button"
            title="展开最近对话"
            aria-label="展开最近对话"
            @click="chatSidebarVisible = true"
          >
            <svg viewBox="0 0 20 20" aria-hidden="true">
              <path
                d="M8 5l5 5-5 5"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
              <path
                d="M4.5 4.5v11"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
              />
            </svg>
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

      <div class="content-wrap">
        <!-- 窄屏抽屉打开时的遮罩：点击关闭 -->
        <div
          v-if="chatSidebarVisible"
          class="sidebar-backdrop"
          @click="chatSidebarVisible = false"
        ></div>

        <ConversationSidebar
          v-show="chatSidebarVisible"
          ref="sidebarRef"
          :current-conversation-id="conversationId"
          :busy="sending"
          @select="selectConversation"
          @new="newConversation"
          @collapse="chatSidebarVisible = false"
          @deleted="handleConversationDeleted"
        />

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
            class="send-button"
            :disabled="!canSend"
            @click="sendMessage"
          >
            {{ sending ? '生成中...' : '发送 ↑' }}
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
  width: 100%;
  height: 100%;
  overflow: hidden;
  background: var(--color-slate-50);
  color: var(--color-slate-800);
}

.main-panel {
  min-width: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
}

/* 横栏下方区域：左侧会话列表 + 右侧问答主体并排 */
.content-wrap {
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: stretch;
}

/* 会话侧边栏遮罩：仅窄屏生效（配合抽屉） */
.sidebar-backdrop {
  display: none;
}

@media (max-width: 900px) {
  .sidebar-backdrop {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 35;
    background: rgba(15, 23, 42, 0.35);
    animation: fade-in 0.15s var(--ease-out);
  }
}

/* 问答主体：消息区可滚动，输入区固定在底部 */
.chat-body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.topbar {
  min-height: 64px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 0 32px;
  background: var(--color-bg);
  border-bottom: 1px solid var(--color-border);
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

/* 横栏标题前的统一图标 */
.header-icon {
  flex-shrink: 0;
  width: 38px;
  height: 38px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: var(--color-primary-50);
  font-size: 19px;
  line-height: 1;
}

/*
 * 展开「最近对话」侧边栏：位于问答界面左上角（标题左侧），
 * 图标与 ConversationSidebar 的收起按钮互为镜像。
 */
.expand-sidebar-button {
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  padding: 0;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-bg);
  color: var(--color-text-muted);
  box-shadow: var(--shadow-xs);
  transition:
    background var(--transition-fast),
    color var(--transition-fast),
    border-color var(--transition-fast);
}

.expand-sidebar-button svg {
  width: 16px;
  height: 16px;
}

.expand-sidebar-button:hover {
  background: var(--color-primary-50);
  border-color: var(--color-primary-200);
  color: var(--color-primary);
}

.page-title{
  font-size: 20px;
  font-weight: 600;
  letter-spacing: -0.01em;
  color: var(--color-text-strong);
}

.page-subtitle {
  color: var(--color-text-subtle);
  font-size: 14px;
  margin-top: 4px;
}

.status-indicator {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #64748b;
  font-size: 12px;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #22c55e;
}

.message-container {
  flex: 1;
  overflow-y: auto;
  padding: 30px max(8%, 24px);
}

.history-loading {
  margin: 14vh auto 0;
  text-align: center;
  color: #64748b;
  font-size: 14px;
}

.welcome {
  max-width: 620px;
  margin: 12vh auto 0;
  text-align: center;
}

.welcome-icon {
  width: 62px;
  height: 62px;
  display: grid;
  place-items: center;
  margin: 0 auto 22px;
  border-radius: 12px;
  background: var(--color-primary);
  color: #fff;
  font-size: 30px;
  box-shadow: var(--shadow-primary);
}

.welcome h1 {
  font-size: 26px;
  color: var(--color-text-strong);
  letter-spacing: -0.5px;
}

.welcome p {
  margin: 14px auto 28px;
  color: var(--color-text-muted);
  line-height: 1.8;
  font-size: 14px;
}

.suggestion-list {
  display: grid;
  gap: 10px;
}

.suggestion-list button {
  padding: 14px 16px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-bg);
  color: var(--color-slate-600);
  text-align: left;
  box-shadow: var(--shadow-xs);
  transition:
    transform var(--transition-fast),
    border-color var(--transition-fast),
    box-shadow var(--transition-fast),
    background var(--transition-fast);
}

.suggestion-list button:hover {
  border-color: var(--color-primary-300);
  background: var(--color-primary-50);
  box-shadow: var(--shadow-md);
  transform: translateY(-2px);
}

.suggestion-list button span {
  margin-right: 10px;
  color: var(--color-primary);
}

.message-row {
  display: flex;
  gap: 14px;
  max-width: 900px;
  margin: 0 auto 30px;
}

.message-row.user {
  flex-direction: row-reverse;
}

.message-row.user .message-avatar {
  background: var(--color-slate-500);
  box-shadow: var(--shadow-sm);
}

.message-body {
  min-width: 0;
  max-width: 85%;
}

.message-role {
  color: var(--color-text-muted);
  font-size: 12px;
  margin-bottom: 9px;
}

.message-row.user .message-role {
  text-align: right;
}

.message-content {
  padding: 14px 17px;
  border-radius: var(--radius-lg);
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  color: var(--color-slate-700);
  font-size: 14px;
  line-height: 1.9;
  box-shadow: var(--shadow-sm);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.message-row.user .message-content {
  background: var(--color-primary);
  border-color: transparent;
  color: #fff;
  box-shadow: var(--shadow-primary-sm);
}

.message-avatar {
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: var(--color-primary);
  color: #fff;
  font-weight: 600;
  box-shadow: var(--shadow-primary-sm);
}

.thinking {
  color: #3b82f6;
}

.typing-dots {
  animation: blink 1s infinite;
}

@keyframes blink {
  50% {
    opacity: 0.2;
  }
}

/* 回答中的引用标记 */
.citation-link {
  display: inline;
  margin: 0 2px;
  padding: 1px 6px;
  border: 0;
  border-radius: var(--radius-sm);
  background: var(--color-primary-50);
  color: var(--color-primary-700);
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
  vertical-align: baseline;
  transition:
    background var(--transition-fast),
    color var(--transition-fast);
}

.citation-link:hover {
  background: var(--color-primary);
  color: #fff;
}

.citation-link:focus-visible {
  outline: 2px solid #3b82f6;
  outline-offset: 2px;
}

.citation-unavailable {
  color: #94a3b8;
  font-size: 12px;
}

/* 依据说明 */
.evidence-notice,
.evidence-warning {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 12px;
  padding: 10px 12px;
  border-radius: 9px;
  font-size: 12px;
  line-height: 1.7;
}

.evidence-notice {
  border: 1px solid #dbeafe;
  background: #eff6ff;
  color: #1e3a8a;
}

.evidence-warning {
  border: 1px solid #fde68a;
  background: #fffbeb;
  color: #b45309;
}

.evidence-notice-icon {
  flex-shrink: 0;
  width: 16px;
  height: 16px;
  margin-top: 1px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: #bfdbfe;
  color: #1e40af;
  font-size: 11px;
  font-weight: 700;
  font-style: normal;
}

/* 引用来源列表 */
.sources-panel {
  margin-top: 12px;
  font-size: 13px;
}

.sources-panel details {
  border: 1px solid #e5e7eb;
  border-radius: 9px;
  background: white;
  padding: 12px;
}

.sources-panel summary {
  cursor: pointer;
  color: #1e40af;
  font-weight: 600;
}

.source-card {
  padding: 13px 0;
  border-bottom: 1px solid #e5e7eb;
}

.source-card:last-child {
  border-bottom: 0;
}

.source-card-active {
  background: #f5f7ff;
  border-radius: 8px;
  padding: 13px 10px;
}

.source-heading {
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  color: #334155;
}

.source-score {
  color: #64748b;
  font-size: 12px;
}

.source-content {
  margin-top: 9px;
  color: #64748b;
  line-height: 1.7;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.source-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 9px;
  color: #94a3b8;
  font-size: 11px;
}

.source-open-button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-top: 10px;
  padding: 6px 10px;
  border: 1px solid #dbeafe;
  border-radius: 6px;
  background: #f5f7ff;
  color: #1e40af;
  font-size: 12px;
  cursor: pointer;
}

.source-open-button:hover {
  background: #eff6ff;
  border-color: #93c5fd;
}

/* 原文详情 */
.source-detail {
  margin-top: 12px;
  padding: 16px;
  border: 1px solid #bfdbfe;
  border-radius: 10px;
  background: #f8faff;
  box-shadow: 0 3px 12px rgba(30, 64, 175, 0.06);
}

.source-detail-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.source-detail-label {
  color: #1e40af;
  font-size: 11px;
  font-weight: 700;
}

.source-detail-title {
  margin-top: 5px;
  color: #1e293b;
  font-size: 14px;
  font-weight: 700;
  overflow-wrap: anywhere;
}

.source-close-button {
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  border: 0;
  border-radius: 6px;
  background: #dbeafe;
  color: #1e40af;
  font-size: 21px;
  line-height: 1;
  cursor: pointer;
}

.source-close-button:hover {
  background: #bfdbfe;
}

.source-detail-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.open-file-button {
  padding: 5px 11px;
  border: 1px solid #bfdbfe;
  border-radius: 7px;
  background: #eff6ff;
  color: #1e3a8a;
  font-size: 12px;
  cursor: pointer;
  white-space: nowrap;
}

.open-file-button:hover:not(:disabled) {
  background: #dbeafe;
}

.open-file-button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.position-hint {
  color: #b45309;
}

.file-message {
  margin-top: 10px;
  padding: 9px 12px;
  border-radius: 8px;
  background: #fffbeb;
  color: #b45309;
  font-size: 12px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.source-detail-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  margin-top: 12px;
  color: #64748b;
  font-size: 11px;
  overflow-wrap: anywhere;
}

.source-detail-content {
  margin-top: 14px;
  padding: 14px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: white;
  color: #334155;
  font-size: 13px;
  line-height: 1.9;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

/* 命中片段前后文 */
.context-status {
  margin-top: 14px;
  padding: 12px 14px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #ffffff;
  color: #64748b;
  font-size: 12px;
  line-height: 1.7;
}

.context-status.error {
  border-color: #fecaca;
  background: #fef2f2;
  color: #b91c1c;
}

.context-fallback {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px dashed #fecaca;
  color: #334155;
  font-size: 13px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.context-list {
  display: grid;
  gap: 10px;
  margin-top: 14px;
}

.context-chunk {
  padding: 12px 14px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #ffffff;
}

.context-chunk.match {
  border-color: #93c5fd;
  background: #eff6ff;
  box-shadow: 0 2px 8px rgba(30, 64, 175, 0.08);
}

.context-chunk.prev,
.context-chunk.next {
  opacity: 0.92;
}

.context-chunk-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.context-role {
  padding: 2px 7px;
  border-radius: 5px;
  background: #f1f5f9;
  color: #64748b;
  font-size: 11px;
  font-weight: 700;
}

.context-chunk.match .context-role {
  background: #1e40af;
  color: #ffffff;
}

.context-index {
  color: #64748b;
  font-size: 11px;
}

.context-pos {
  color: #94a3b8;
  font-size: 11px;
}

.context-chunk-body {
  color: #334155;
  font-size: 13px;
  line-height: 1.85;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.source-detail-footer {
  margin-top: 10px;
  color: #94a3b8;
  font-size: 11px;
  line-height: 1.6;
}

.error-banner {
  margin: 0 8% 10px;
  padding: 11px 14px;
  border: 1px solid var(--color-danger-100);
  border-radius: var(--radius-md);
  background: var(--color-danger-50);
  color: var(--color-danger-600);
  font-size: 13px;
}

.input-area {
  flex-shrink: 0;
  padding: 18px 8% 20px;
  background:
    linear-gradient(180deg, rgba(248, 250, 252, 0), #ffffff 40%);
  border-top: 1px solid var(--color-border);
}

.input-box {
  display: flex;
  align-items: flex-end;
  gap: 12px;
  max-width: 900px;
  margin: 0 auto;
  padding: 12px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-lg);
  background: var(--color-bg);
  box-shadow: var(--shadow-md);
  transition:
    border-color var(--transition-fast),
    box-shadow var(--transition-fast);
}

.input-box:focus-within {
  border-color: var(--color-primary-400);
  box-shadow:
    0 0 0 2px var(--color-slate-50),
    0 0 0 4px var(--color-focus);
}

.input-box textarea {
  flex: 1;
  min-width: 0;
  resize: none;
  border: 0;
  outline: none;
  background: transparent;
  color: var(--color-slate-800);
  font-family: inherit;
  font-size: 14px;
  line-height: 1.6;
}

.input-box textarea::placeholder {
  color: var(--color-text-subtle);
}

.send-button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 10px 18px;
  border: 0;
  border-radius: var(--radius-md);
  background: var(--color-primary);
  color: #fff;
  font-weight: 600;
  box-shadow: var(--shadow-primary-sm);
  transition:
    transform var(--transition-fast),
    filter var(--transition-fast),
    box-shadow var(--transition-fast);
  white-space: nowrap;
}

.send-button:hover:not(:disabled) {
  filter: brightness(1.07);
  transform: translateY(-1px);
  box-shadow: var(--shadow-primary);
}

.send-button:active:not(:disabled) {
  transform: translateY(0);
}

.send-button:disabled {
  background: var(--color-primary-200);
  box-shadow: none;
  cursor: not-allowed;
}

.input-hint {
  max-width: 900px;
  margin: 10px auto 0;
  color: var(--color-text-subtle);
  font-size: 11px;
  text-align: center;
}

@media (max-width: 760px) {
  .topbar {
    padding: 0 18px;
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
    padding: 12px;
  }

  .context-chunk {
    padding: 10px 11px;
  }

  .welcome {
    margin-top: 8vh;
  }

  .welcome h1 {
    font-size: 21px;
  }
}
</style>

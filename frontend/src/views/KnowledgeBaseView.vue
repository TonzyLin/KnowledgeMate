
<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  backfillDocumentMetadata,
  deleteDocument,
  deleteDocumentVersion,
  getDocumentChunks,
  getDocumentDetail,
  getDocumentStats,
  getDocumentVersions,
  getDocuments,
  getTasks,
  openDocumentFile,
  retryTask,
  rollbackDocumentVersion,
  updateDocumentVersion,
  uploadDocument,
} from '../api/documents'
import type {
  ChunkItem,
  DocumentDetail,
  DocumentItem,
  DocumentStats,
  DocumentTask,
  DocumentVersion,
} from '../api/documents'

const documents = ref<DocumentItem[]>([])
const total = ref(0)
const loading = ref(false)
const uploading = ref(false)
const deletingId = ref<string | null>(null)

const stats = ref<DocumentStats | null>(null)
const tasks = ref<DocumentTask[]>([])
const retryingTaskId = ref<string | null>(null)

const searchKeyword = ref('')
const activeSearch = ref('')

const errorMessage = ref('')
const successMessage = ref('')
const taskMessage = ref('')

const selectedFiles = ref<File[]>([])
const fileInput = ref<HTMLInputElement | null>(null)

const detailVisible = ref(false)
const detailLoading = ref(false)
const selectedDocument = ref<DocumentDetail | null>(null)
const detailVersions = ref<DocumentVersion[]>([])
const detailChunks = ref<ChunkItem[]>([])
const detailChunkTotal = ref(0)
const detailChunkLoading = ref(false)
const detailChunkVersion = ref<number | null>(null)
const visibleChunkCount = ref(20)

const versionFile = ref<File | null>(null)
const versionFileInput = ref<HTMLInputElement | null>(null)
const updatingVersion = ref(false)

const targetVersion = ref<number | null>(null)
const rollingBack = ref(false)

const deleteVersionNumber = ref<number | null>(null)
const deletingVersion = ref(false)

// 原始文件与定位信息回填
const openingFileId = ref<string | null>(null)
const fileMessage = ref('')
const backfilling = ref(false)
const backfillMessage = ref('')

const pageSize = 50
const offset = ref(0)

let taskPollingTimer: ReturnType<typeof setTimeout> | null = null

const canPrevious = computed(() => offset.value > 0)
const canNext = computed(() => offset.value + pageSize < total.value)

const visibleChunks = computed(() =>
  detailChunks.value.slice(0, visibleChunkCount.value),
)

const statusSummary = computed(() => {
  const counts = stats.value?.status_counts || {}

  return {
    success: counts.success || 0,
    failure: counts.failure || 0,
    pending:
      (counts.pending || 0) +
      (counts.processing || 0) +
      (counts.retrying || 0),
  }
})

const fileTypeSummary = computed(() => {
  const counts = stats.value?.file_type_counts || {}

  return Object.entries(counts)
    .map(([type, count]) => `${getFileTypeLabel(type)} ${count}`)
    .join(' · ')
})

const canRollback = computed(() => {
  return (
    targetVersion.value !== null &&
    Number.isInteger(targetVersion.value) &&
    targetVersion.value > 0 &&
    !rollingBack.value
  )
})

const canDeleteVersion = computed(() => {
  return (
    deleteVersionNumber.value !== null &&
    Number.isInteger(deleteVersionNumber.value) &&
    deleteVersionNumber.value > 0 &&
    !deletingVersion.value
  )
})

onMounted(() => {
  refreshAll()
})

onBeforeUnmount(() => {
  stopTaskPolling()
})

function stopTaskPolling() {
  if (taskPollingTimer) {
    clearTimeout(taskPollingTimer)
    taskPollingTimer = null
  }
}

async function refreshAll() {
  await Promise.all([
    loadDocuments(),
    loadStats(),
    loadTasks(),
  ])
}

async function loadDocuments() {
  loading.value = true
  errorMessage.value = ''

  try {
    const result = await getDocuments(
      pageSize,
      offset.value,
      activeSearch.value || undefined,
    )

    documents.value = result.documents || []
    total.value = result.total || 0
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : '加载文档列表失败'
  } finally {
    loading.value = false
  }
}

async function loadStats() {
  try {
    stats.value = await getDocumentStats()
  } catch (error) {
    console.warn('加载知识库统计失败：', error)
  }
}

async function loadTasks() {
  try {
    const result = await getTasks(10, 0)
    tasks.value = result.tasks || []
  } catch (error) {
    console.warn('加载处理任务失败：', error)
  }
}

async function handleSearch() {
  activeSearch.value = searchKeyword.value.trim()
  offset.value = 0
  await loadDocuments()
}

async function clearSearch() {
  searchKeyword.value = ''
  activeSearch.value = ''
  offset.value = 0
  await loadDocuments()
}

function hasActiveTasks() {
  return tasks.value.some((task) =>
    ['pending', 'processing', 'retrying'].includes(task.status),
  )
}

function startGlobalPolling() {
  stopTaskPolling()

  const poll = async () => {
    await refreshAll()

    if (hasActiveTasks()) {
      taskPollingTimer = setTimeout(poll, 3000)
    } else {
      stopTaskPolling()
    }
  }

  taskPollingTimer = setTimeout(poll, 1500)
}

function chooseFile() {
  fileInput.value?.click()
}

function handleFileChange(event: Event) {
  const target = event.target as HTMLInputElement
  const picked = Array.from(target.files || [])

  errorMessage.value = ''
  successMessage.value = ''

  // 选择时立即预检大小 / 类型，超限文件直接剔除并提示，
  // 避免用户点击上传后才收到服务端 413 却看不到原因。
  const limits = stats.value?.upload_limits
  const maxMb = limits?.max_upload_size_mb
  const allowed = limits?.allowed_extensions

  const accepted: File[] = []
  const rejected: string[] = []

  for (const file of picked) {
    const extension = file.name.split('.').pop()?.toLowerCase() || ''

    if (allowed && !allowed.includes(extension)) {
      rejected.push(`${file.name}：不支持的类型 .${extension}`)
      continue
    }

    if (maxMb && file.size > maxMb * 1024 * 1024) {
      rejected.push(
        `${file.name}：超过 ${maxMb} MB 上限（${(file.size / 1024 / 1024).toFixed(1)} MB）`,
      )
      continue
    }

    accepted.push(file)
  }

  if (rejected.length) {
    errorMessage.value = `以下文件未通过预检：${rejected.join('；')}`
  }

  selectedFiles.value = accepted

  // 允许重复选择同一文件：清空 input 的值
  target.value = ''
}

async function handleUpload() {
  if (!selectedFiles.value.length || uploading.value) return

  uploading.value = true
  errorMessage.value = ''
  successMessage.value = ''
  taskMessage.value = ''

  const files = [...selectedFiles.value]
  const uploaded: string[] = []
  const failed: string[] = []

  for (const file of files) {
    try {
      const result = await uploadDocument(file)
      uploaded.push(result.file_name)
      taskMessage.value =
        `最近提交：${result.file_name}（${result.status}）`
    } catch (error) {
      failed.push(
        `${file.name}：${
          error instanceof Error ? error.message : '上传失败'
        }`,
      )
    }
  }

  selectedFiles.value = []

  if (fileInput.value) {
    fileInput.value.value = ''
  }

  if (uploaded.length) {
    successMessage.value =
      `已提交 ${uploaded.length} 个文件：${uploaded.join('、')}`
  }

  if (failed.length) {
    errorMessage.value = failed.join('；')
  }

  uploading.value = false

  await refreshAll()
  startGlobalPolling()
}

/**
 * 打开文档详情
 */
async function openDocumentDetail(document: DocumentItem) {
  detailVisible.value = true
  detailLoading.value = true
  selectedDocument.value = null
  detailVersions.value = []
  detailChunks.value = []
  detailChunkTotal.value = 0
  detailChunkVersion.value = null
  visibleChunkCount.value = 20

  targetVersion.value = null
  deleteVersionNumber.value = null
  versionFile.value = null

  errorMessage.value = ''
  successMessage.value = ''
  fileMessage.value = ''
  backfillMessage.value = ''

  try {
    const detail = await getDocumentDetail(document.document_id)

    selectedDocument.value = { ...document, ...detail }

    targetVersion.value = Math.max(
      1,
      selectedDocument.value.version - 1,
    )

    await Promise.all([
      loadDetailVersions(document.document_id),
      loadDetailChunks(
        document.document_id,
        selectedDocument.value.version,
      ),
    ])
  } catch (error) {
    detailVisible.value = false

    const status = (error as Error & { status?: number }).status

    // 处理失败或尚未入库完成时，任务里可能已有 document_id，
    // 但向量数据并不存在，详情接口会返回 404。
    // 直接显示「文档不存在」会让用户无从下手，这里给出下一步动作。
    if (status === 404) {
      errorMessage.value =
        '该文档尚未完成入库或已被删除，请刷新列表后重试；若仍失败，请重新上传。'

      await refreshAll()
      return
    }

    errorMessage.value =
      error instanceof Error ? error.message : '获取文档详情失败'
  } finally {
    detailLoading.value = false
  }
}

async function loadDetailVersions(documentId: string) {
  try {
    const result = await getDocumentVersions(documentId)
    detailVersions.value = result.versions || []
  } catch (error) {
    console.warn('加载文档版本失败：', error)
    detailVersions.value = []
  }
}

async function loadDetailChunks(
  documentId: string,
  version?: number | null,
) {
  detailChunkLoading.value = true

  try {
    const result = await getDocumentChunks(documentId, version ?? null)
    detailChunks.value = result.chunks || []
    detailChunkTotal.value = result.total || 0
    detailChunkVersion.value = result.version
  } catch (error) {
    detailChunks.value = []
    detailChunkTotal.value = 0
  } finally {
    detailChunkLoading.value = false
  }
}

function showMoreChunks() {
  visibleChunkCount.value += 20
}

async function retryTaskById(
  taskId: string | null | undefined,
  fileName: string,
) {
  if (!taskId) {
    errorMessage.value = '该文档缺少任务信息，无法重试。'
    return
  }

  if (retryingTaskId.value) return

  const confirmed = window.confirm(
    `确定重试「${fileName}」的处理任务吗？`,
  )

  if (!confirmed) return

  retryingTaskId.value = taskId
  errorMessage.value = ''
  successMessage.value = ''

  try {
    const result = await retryTask(taskId)

    successMessage.value =
      result.message || '已重新提交处理任务。'

    await refreshAll()
    startGlobalPolling()
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : '重试处理任务失败'
  } finally {
    retryingTaskId.value = null
  }
}

function closeDocumentDetail() {
  detailVisible.value = false
  selectedDocument.value = null
  detailVersions.value = []
  detailChunks.value = []
  detailChunkTotal.value = 0
  versionFile.value = null
  targetVersion.value = null
  deleteVersionNumber.value = null
}

/**
 * 选择新版本文件
 */
function chooseVersionFile() {
  versionFileInput.value?.click()
}

function handleVersionFileChange(event: Event) {
  const target = event.target as HTMLInputElement
  versionFile.value = target.files?.[0] || null
}

/**
 * 上传新版本
 */
async function handleUpdateVersion() {
  if (!selectedDocument.value || !versionFile.value) return
  if (updatingVersion.value) return

  const documentId = selectedDocument.value.document_id

  const confirmed = window.confirm(
    `确定为「${selectedDocument.value.file_name}」上传新版本吗？`,
  )

  if (!confirmed) return

  updatingVersion.value = true
  errorMessage.value = ''
  successMessage.value = ''

  try {
    const result = await updateDocumentVersion(
      documentId,
      versionFile.value,
    )

    successMessage.value =
      result.message || '新版本已提交处理。'

    versionFile.value = null

    if (versionFileInput.value) {
      versionFileInput.value.value = ''
    }

    await refreshSelectedDocument(documentId)
    await loadDocuments()
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : '上传新版本失败'
  } finally {
    updatingVersion.value = false
  }
}

/**
 * 回滚到指定版本
 */
async function handleRollback() {
  if (!selectedDocument.value || !canRollback.value) return

  const version = targetVersion.value!
  const documentId = selectedDocument.value.document_id

  if (version === selectedDocument.value.version) {
    errorMessage.value = '目标版本就是当前版本，无需回滚。'
    return
  }

  const confirmed = window.confirm(
    `确定将文档回滚到版本 ${version} 吗？`,
  )

  if (!confirmed) return

  rollingBack.value = true
  errorMessage.value = ''
  successMessage.value = ''

  try {
    const result = await rollbackDocumentVersion(
      documentId,
      version,
    )

    successMessage.value =
      result.message || `已提交回滚到版本 ${version} 的操作。`

    await refreshSelectedDocument(documentId)
    await loadDocuments()
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : '文档版本回滚失败'
  } finally {
    rollingBack.value = false
  }
}

/**
 * 删除指定版本
 */
async function handleDeleteVersion() {
  if (!selectedDocument.value || !canDeleteVersion.value) return

  const version = deleteVersionNumber.value!
  const documentId = selectedDocument.value.document_id

  if (version === selectedDocument.value.version) {
    errorMessage.value =
      '不能通过此操作删除当前版本。请先回滚到其他版本。'
    return
  }

  const confirmed = window.confirm(
    `确定删除文档版本 ${version} 吗？此操作不可撤销。`,
  )

  if (!confirmed) return

  deletingVersion.value = true
  errorMessage.value = ''
  successMessage.value = ''

  try {
    const result = await deleteDocumentVersion(
      documentId,
      version,
    )

    successMessage.value =
      result.message || `版本 ${version} 删除操作已完成。`

    deleteVersionNumber.value = null

    await refreshSelectedDocument(documentId)
    await loadDocuments()
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : '删除文档版本失败'
  } finally {
    deletingVersion.value = false
  }
}

/**
 * 重新获取当前文档详情
 */
async function refreshSelectedDocument(documentId: string) {
  const detail = await getDocumentDetail(documentId)

  selectedDocument.value = selectedDocument.value
    ? { ...selectedDocument.value, ...detail }
    : (detail as DocumentDetail)

  await Promise.all([
    loadDetailVersions(documentId),
    loadDetailChunks(documentId, detail.version),
  ])
}

async function handleDelete(document: DocumentItem) {
  if (deletingId.value) return

  const confirmed = window.confirm(
    `确定删除文档「${document.file_name}」吗？`,
  )

  if (!confirmed) return

  deletingId.value = document.document_id
  errorMessage.value = ''
  successMessage.value = ''

  try {
    await deleteDocument(document.document_id)

    successMessage.value = `文档 ${document.file_name} 已删除。`

    if (
      documents.value.length === 1 &&
      offset.value > 0
    ) {
      offset.value = Math.max(0, offset.value - pageSize)
    }

    await refreshAll()
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : '删除文档失败'
  } finally {
    deletingId.value = null
  }
}

/**
 * 打开某个文档版本的原始文件。
 *
 * 原始文件是否可用由后端按 user_id 校验；
 * 未保留时给出可操作的原因，而不是静默失败。
 */
async function openOriginal(document: DocumentItem | DocumentDetail) {
  if (openingFileId.value) return

  openingFileId.value = document.document_id
  fileMessage.value = ''
  errorMessage.value = ''

  try {
    const version =
      typeof document.version === 'number' && document.version > 0
        ? document.version
        : null

    await openDocumentFile(document.document_id, {
      version,
      fileName: document.file_name || 'document',
    })
  } catch (error) {
    fileMessage.value =
      error instanceof Error ? error.message : '打开原始文件失败'
  } finally {
    openingFileId.value = null
  }
}

/**
 * 回填历史文档的定位元数据（char_start / char_end / 段落号等）。
 *
 * 只补齐缺失值，可重复执行；完成后自动刷新分块预览。
 */
async function handleBackfillMetadata() {
  if (!selectedDocument.value || backfilling.value) return

  const documentId = selectedDocument.value.document_id

  backfilling.value = true
  backfillMessage.value = ''
  errorMessage.value = ''

  const targetVersionValue = detailChunkVersion.value

  try {
    const result = await backfillDocumentMetadata(documentId, {
      allVersions: true,
    })

    const updated = result.updated_chunks ?? 0

    backfillMessage.value = updated
      ? `已为 ${updated} 个知识片段补齐定位信息。`
      : '该文档的定位信息已完整，无需补齐。'

    await refreshSelectedDocument(documentId)
    await loadDetailChunks(documentId, targetVersionValue)
  } catch (error) {
    backfillMessage.value =
      error instanceof Error ? error.message : '回填定位信息失败'
  } finally {
    backfilling.value = false
  }
}

async function previousPage() {
  if (!canPrevious.value || loading.value) return

  offset.value = Math.max(0, offset.value - pageSize)
  await loadDocuments()
}async function nextPage() {
  if (!canNext.value || loading.value) return

  offset.value += pageSize
  await loadDocuments()
}

function formatDate(value?: string | null) {
  if (!value) return '暂无'

  const date = new Date(value)

  if (Number.isNaN(date.getTime())) return '暂无'

  return date.toLocaleString()
}

function formatFileSize(bytes?: number | null) {
  if (typeof bytes !== 'number' || bytes < 0) return '—'

  if (bytes < 1024) return `${bytes} B`

  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`
  }

  if (bytes < 1024 * 1024 * 1024) {
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`
  }

  return `${(bytes / 1024 / 1024 / 1024).toFixed(1)} GB`
}

function getFileTypeLabel(type?: string | null) {
  if (!type) return '—'

  const labels: Record<string, string> = {
    pdf: 'PDF',
    docx: 'Word',
    doc: 'Word',
    txt: 'TXT',
    md: 'Markdown',
    markdown: 'Markdown',
    unknown: '未知',
  }

  return labels[type] || type.toUpperCase()
}

function getStatusLabel(status?: string | null) {
  if (!status) return '未知'

  const labels: Record<string, string> = {
    pending: '待处理',
    processing: '处理中',
    retrying: '重试中',
    success: '成功',
    failure: '失败',
  }

  return labels[status] || status
}
</script>

<template>
  <div class="knowledge-layout">
    <main class="main-panel">
      <header class="topbar">
        <div class="topbar-left">
          <span class="header-icon">📚</span>
          <div>
            <div class="page-title">知识库管理</div>
            <div class="page-subtitle">
              上传、查看和管理你的知识库文档
            </div>
          </div>
        </div>

        <button class="refresh-button" @click="loadDocuments">
          刷新列表
        </button>
      </header>

      <section class="content">
        <!-- 全局操作反馈：任何失败的接口调用都必须可见，不再静默吞掉 -->
        <div v-if="errorMessage" class="alert alert-error" role="alert">
          {{ errorMessage }}
        </div>

        <div v-if="successMessage" class="alert alert-success">
          {{ successMessage }}
        </div>

        <div class="stats-row">
          <div class="stat-card">
            <div class="stat-label">文档总数</div>
            <div class="stat-value">
              {{ stats?.document_count ?? total }}
            </div>
            <div class="stat-sub">
              {{ fileTypeSummary || '暂无类型数据' }}
            </div>
          </div>

          <div class="stat-card">
            <div class="stat-label">知识片段</div>
            <div class="stat-value">{{ stats?.chunk_count ?? 0 }}</div>
            <div class="stat-sub">全部文档累计</div>
          </div>

          <div class="stat-card">
            <div class="stat-label">处理成功</div>
            <div class="stat-value">{{ statusSummary.success }}</div>
            <div class="stat-sub">
              失败 {{ statusSummary.failure }} · 待处理
              {{ statusSummary.pending }}
            </div>
          </div>

          <div class="stat-card">
            <div class="stat-label">当前页文档</div>
            <div class="stat-value">{{ documents.length }}</div>
            <div class="stat-sub">共 {{ total }} 条匹配结果</div>
          </div>
        </div>

        <section class="upload-card">
          <div class="section-heading">
            <div>
              <h2>上传新文档</h2>
              <p>选择文件并提交，系统会在后台异步解析和建立索引。</p>
            </div>
          </div>

          <input
            ref="fileInput"
            type="file"
            hidden
            multiple
            accept=".pdf,.docx,.txt,.md,.markdown"
            @change="handleFileChange"
          />

          <div class="upload-controls">
            <button
              class="choose-button"
              :disabled="uploading"
              @click="chooseFile"
            >
              选择文件
            </button>

            <span class="file-name">
              {{
                selectedFiles.length
                  ? `已选择 ${selectedFiles.length} 个文件：${selectedFiles
                      .map((file) => file.name)
                      .join('、')}`
                  : '尚未选择文件（支持多选）'
              }}
            </span>

            <button
              class="upload-button"
              :disabled="!selectedFiles.length || uploading"
              @click="handleUpload"
            >
              {{
                uploading
                  ? '提交中...'
                  : `开始上传${
                      selectedFiles.length
                        ? `（${selectedFiles.length}）`
                        : ''
                    }`
              }}
            </button>
          </div>

          <p class="upload-hint">
            支持 PDF、Word（.docx）、TXT、Markdown；每次可选择一个或多个文件。实际可上传类型及大小限制以服务端校验为准。
          </p>

          <div v-if="errorMessage" class="alert alert-error" role="alert">
            {{ errorMessage }}
          </div>

          <div v-if="successMessage" class="alert alert-success">
            {{ successMessage }}
          </div>

          <div v-if="taskMessage" class="task-message">
            {{ taskMessage }}
          </div>
        </section>

        <section v-if="tasks.length" class="task-card">
          <div class="document-heading">
            <div>
              <h2>最近处理任务</h2>
              <p>
                展示最近 10 条任务状态；失败任务可在原始文件保留期内重试。
              </p>
            </div>

            <button class="refresh-button" @click="refreshAll">
              刷新
            </button>
          </div>

          <div class="task-list">
            <div
              v-for="task in tasks"
              :key="task.task_id"
              class="task-row"
            >
              <div class="task-main">
                <span class="task-name">{{ task.file_name }}</span>

                <span
                  class="status-badge"
                  :class="`status-${task.status}`"
                >
                  {{ getStatusLabel(task.status) }}
                </span>
              </div>

              <div class="task-meta">
                <span>{{ formatDate(task.created_at) }}</span>
                <span v-if="task.file_size">
                  {{ formatFileSize(task.file_size) }}
                </span>
                <span v-if="task.chunk_count">
                  片段 {{ task.chunk_count }}
                </span>
              </div>

              <div v-if="task.error_message" class="task-error">
                {{ task.error_message }}
              </div>

              <button
                v-if="task.status === 'failure'"
                class="retry-button"
                :disabled="retryingTaskId === task.task_id"
                @click="retryTaskById(task.task_id, task.file_name)"
              >
                {{
                  retryingTaskId === task.task_id
                    ? '提交中...'
                    : '重试'
                }}
              </button>
            </div>
          </div>
        </section>

        <div v-if="successMessage" class="success-banner">
          {{ successMessage }}
        </div>

        <div v-if="errorMessage" class="error-banner">
          {{ errorMessage }}
        </div>

        <section class="document-card">
          <div class="document-heading">
            <div>
              <h2>我的知识库</h2>
              <p>查看文档详情，管理文档版本。</p>
            </div>

            <span class="total-label">
              共 {{ total }} 份文档
            </span>
          </div>

          <div class="toolbar">
            <input
              v-model="searchKeyword"
              class="search-input"
              type="search"
              placeholder="按文件名搜索"
              @keydown.enter="handleSearch"
            />

            <button class="choose-button" @click="handleSearch">
              搜索
            </button>

            <button
              v-if="activeSearch"
              class="choose-button"
              @click="clearSearch"
            >
              清除
            </button>

            <span v-if="activeSearch" class="filter-hint">
              筛选：{{ activeSearch }}
            </span>
          </div>

          <div v-if="loading" class="empty-state">
            正在加载文档...
          </div>

          <div v-else-if="documents.length === 0" class="empty-state">
            <div class="empty-icon">▤</div>
            <h3>知识库暂时为空</h3>
            <p>上传第一份文档，开始构建你的专属知识库。</p>
          </div>

          <div v-else class="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th>文档名称</th>
                  <th>类型</th>
                  <th>大小</th>
                  <th>版本</th>
                  <th>片段</th>
                  <th>状态</th>
                  <th>上传时间</th>
                  <th>操作</th>
                </tr>
              </thead>

              <tbody>
                <tr
                  v-for="document in documents"
                  :key="document.document_id"
                >
                  <td>
                    <button
                      class="document-link"
                      @click="openDocumentDetail(document)"
                    >
                      {{ document.file_name }}
                    </button>

                    <div class="document-id">
                      {{ document.document_id }}
                    </div>
                  </td>

                  <td>{{ getFileTypeLabel(document.file_type) }}</td>

                  <td>{{ formatFileSize(document.file_size) }}</td>

                  <td>v{{ document.version }}</td>

                  <td>{{ document.chunk_count }}</td>

                  <td>
                    <span
                      v-if="document.status"
                      class="status-badge"
                      :class="`status-${document.status}`"
                    >
                      {{ getStatusLabel(document.status) }}
                    </span>

                    <span v-else class="status-badge status-unknown">
                      未知
                    </span>

                    <div
                      v-if="document.error_message"
                      class="status-error"
                      :title="document.error_message"
                    >
                      {{ document.error_message }}
                    </div>
                  </td>

                  <td>{{ formatDate(document.uploaded_at) }}</td>

                  <td>
                    <div class="row-actions">
                      <button
                        class="detail-button"
                        @click="openDocumentDetail(document)"
                      >
                        详情
                      </button>

                      <button
                        v-if="document.has_original_file"
                        class="file-button"
                        :disabled="openingFileId === document.document_id"
                        @click="openOriginal(document)"
                      >
                        {{
                          openingFileId === document.document_id
                            ? '打开中...'
                            : '原文'
                        }}
                      </button>

                      <button
                        v-if="document.status === 'failure'"
                        class="retry-button"
                        :disabled="
                          retryingTaskId === document.task_id
                        "
                        @click="
                          retryTaskById(
                            document.task_id,
                            document.file_name,
                          )
                        "
                      >
                        {{
                          retryingTaskId === document.task_id
                            ? '提交中...'
                            : '重试'
                        }}
                      </button>

                      <button
                        class="delete-button"
                        :disabled="deletingId === document.document_id"
                        @click="handleDelete(document)"
                      >
                        {{
                          deletingId === document.document_id
                            ? '删除中...'
                            : '删除'
                        }}
                      </button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <div class="pagination">
            <button
              :disabled="!canPrevious || loading"
              @click="previousPage"
            >
              上一页
            </button>

            <span>
              {{ total === 0 ? 0 : offset + 1 }} -
              {{ Math.min(offset + pageSize, total) }}
              / {{ total }}
            </span>

            <button
              :disabled="!canNext || loading"
              @click="nextPage"
            >
              下一页
            </button>
          </div>
        </section>
      </section>
    </main>

    <!-- 文档详情与版本管理弹窗 -->
    <div
      v-if="detailVisible"
      class="modal-mask"
      @click.self="closeDocumentDetail"
    >
      <section class="detail-modal">
        <header class="modal-header">
          <div>
            <h2>文档详情与版本管理</h2>
            <p>查看文档信息并执行版本操作。</p>
          </div>

          <button
            class="close-button"
            @click="closeDocumentDetail"
          >
            ×
          </button>
        </header>

        <div v-if="detailLoading" class="modal-loading">
          正在加载文档详情...
        </div>

        <template v-else-if="selectedDocument">
          <section class="detail-section">
            <h3>基本信息</h3>

            <div class="detail-grid">
              <div class="detail-field">
                <span>文档名称</span>
                <strong>{{ selectedDocument.file_name }}</strong>
              </div>

              <div class="detail-field">
                <span>当前版本</span>
                <strong>v{{ selectedDocument.version }}</strong>
              </div>

              <div class="detail-field">
                <span>知识片段数量</span>
                <strong>{{ selectedDocument.chunk_count }}</strong>
              </div>

              <div class="detail-field">
                <span>文件类型 / 大小</span>
                <strong>
                  {{ getFileTypeLabel(selectedDocument.file_type) }} ·
                  {{ formatFileSize(selectedDocument.file_size) }}
                </strong>
              </div>

              <div class="detail-field">
                <span>处理状态</span>
                <strong>
                  <span
                    v-if="selectedDocument.status"
                    class="status-badge"
                    :class="`status-${selectedDocument.status}`"
                  >
                    {{ getStatusLabel(selectedDocument.status) }}
                  </span>
                  <span v-else>未知</span>
                </strong>
              </div>

              <div class="detail-field">
                <span>文档 ID</span>
                <strong class="breakable">
                  {{ selectedDocument.document_id }}
                </strong>
              </div>

              <div class="detail-field">
                <span>文件哈希</span>
                <strong class="breakable">
                  {{ selectedDocument.file_hash || '暂无' }}
                </strong>
              </div>

              <div class="detail-field">
                <span>创建时间</span>
                <strong>
                  {{ formatDate(selectedDocument.created_at) }}
                </strong>
              </div>

              <div class="detail-field">
                <span>更新时间</span>
                <strong>
                  {{ formatDate(selectedDocument.updated_at) }}
                </strong>
              </div>
            </div>
          </section>

          <section class="detail-section">
            <h3>原文与定位</h3>
            <p class="section-description">
              原始文件按版本保留，打开前会校验文档归属；定位信息用于把引用精确指回原文片段。
            </p>

            <div class="detail-grid">
              <div class="detail-field">
                <span>原始文件</span>
                <strong>
                  <template v-if="selectedDocument.original_file">
                    v{{ selectedDocument.original_file.version }} ·
                    {{ formatFileSize(selectedDocument.original_file.file_size) }}
                  </template>
                  <template
                    v-else-if="
                      selectedDocument.available_original_versions &&
                      selectedDocument.available_original_versions.length
                  "
                  >
                    当前版本未保留，仅保留
                    v{{ selectedDocument.available_original_versions.join('、v') }}
                  </template>
                  <template v-else>未保留（重新上传后可打开）</template>
                </strong>
              </div>

              <div class="detail-field">
                <span>片段定位</span>
                <strong>
                  {{
                    detailChunks.length
                      ? `${detailChunks.filter((item) => item.char_start !== null && item.char_start !== undefined).length} / ${detailChunks.length} 个片段已具备位置`
                      : '暂无片段'
                  }}
                </strong>
              </div>
            </div>

            <div class="detail-actions">
              <button
                class="file-button"
                :disabled="
                  !selectedDocument.available_original_versions ||
                  !selectedDocument.available_original_versions.length ||
                  openingFileId === selectedDocument.document_id
                "
                @click="openOriginal(selectedDocument)"
              >
                {{
                  openingFileId === selectedDocument.document_id
                    ? '打开中...'
                    : '打开原文'
                }}
              </button>

              <button
                class="backfill-button"
                :disabled="backfilling"
                @click="handleBackfillMetadata"
              >
                {{ backfilling ? '回填中...' : '补齐定位信息' }}
              </button>
            </div>

            <div v-if="fileMessage" class="inline-message">
              {{ fileMessage }}
            </div>

            <div v-if="backfillMessage" class="inline-message">
              {{ backfillMessage }}
            </div>
          </section>

          <section class="detail-section">
            <h3>历史版本</h3>
            <p class="section-description">
              当前版本 v{{ selectedDocument.version }}；历史版本按版本号从新到旧排列。
            </p>

            <div v-if="detailVersions.length" class="version-list">
              <div
                v-for="version in detailVersions"
                :key="version.version"
                class="version-item"
                :class="{
                  current: version.version === selectedDocument.version,
                }"
              >
                <div>
                  <strong>v{{ version.version }}</strong>
                  <span class="version-meta">
                    {{ version.chunk_count }} 个片段
                  </span>
                </div>

                <span
                  v-if="version.version === selectedDocument.version"
                  class="version-current"
                >
                  当前
                </span>
              </div>
            </div>

            <div v-else class="empty-inline">暂无版本数据</div>
          </section>

          <section class="detail-section">
            <h3>
              文档分块（v{{ detailChunkVersion ?? selectedDocument.version }}）
            </h3>
            <p class="section-description">
              展示前
              {{ Math.min(visibleChunkCount, detailChunkTotal) }} /
              {{ detailChunkTotal }} 个 Chunk；旧文档可能缺少页码或偏移信息。
            </p>

            <div v-if="detailChunkLoading" class="empty-inline">
              正在加载分块...
            </div>

            <div v-else-if="!visibleChunks.length" class="empty-inline">
              暂无分块数据
            </div>

            <div v-else class="chunk-list">
              <div
                v-for="chunk in visibleChunks"
                :key="
                  chunk.chunk_id ??
                  chunk.chunk_index ??
                  'chunk'
                "
                class="chunk-item"
              >
                <div class="chunk-head">
                  <span class="chunk-index">
                    #{{ (chunk.chunk_index ?? 0) + 1 }}
                  </span>

                  <span
                    v-if="typeof chunk.page_number === 'number'"
                    class="chunk-pos"
                  >
                    第 {{ chunk.page_number }} 页
                  </span>

                  <span
                    v-if="typeof chunk.paragraph_index === 'number'"
                    class="chunk-pos"
                  >
                    第 {{ chunk.paragraph_index + 1 }} 段
                  </span>

                  <span
                    v-if="
                      typeof chunk.char_start === 'number' &&
                      typeof chunk.char_end === 'number'
                    "
                    class="chunk-pos"
                  >
                    字符 {{ chunk.char_start }}–{{ chunk.char_end }}
                  </span>
                </div>

                <div class="chunk-body">{{ chunk.content }}</div>
              </div>

              <button
                v-if="visibleChunkCount < detailChunkTotal"
                class="choose-button"
                @click="showMoreChunks"
              >
                加载更多（剩余
                {{ detailChunkTotal - visibleChunkCount }}）
              </button>
            </div>
          </section>

          <section class="detail-section">
            <h3>上传新版本</h3>
            <p class="section-description">
              上传同一文档的新内容，交由后端版本更新流程处理。
            </p>

            <input
              ref="versionFileInput"
              type="file"
              hidden
              accept=".pdf,.docx,.txt,.md,.markdown"
              @change="handleVersionFileChange"
            />

            <div class="version-controls">
              <button
                class="choose-button"
                :disabled="updatingVersion"
                @click="chooseVersionFile"
              >
                选择新版本文件
              </button>

              <span class="file-name">
                {{ versionFile?.name || '尚未选择文件' }}
              </span>

              <button
                class="upload-button"
                :disabled="!versionFile || updatingVersion"
                @click="handleUpdateVersion"
              >
                {{ updatingVersion ? '处理中...' : '上传新版本' }}
              </button>
            </div>
          </section>

          <section class="detail-section">
            <h3>版本回滚</h3>
            <p class="section-description">
              输入需要恢复的历史版本号。版本号必须存在且符合后端规则。
            </p>

            <div class="operation-controls">
              <label for="target-version">目标版本号</label>

              <input
                id="target-version"
                v-model.number="targetVersion"
                type="number"
                min="1"
                step="1"
                placeholder="例如：1"
              />

              <button
                class="operation-button"
                :disabled="!canRollback"
                @click="handleRollback"
              >
                {{ rollingBack ? '回滚中...' : '执行回滚' }}
              </button>
            </div>
          </section>

          <section class="detail-section danger-section">
            <h3>删除指定版本</h3>
            <p class="section-description">
              删除指定历史版本。删除前请确认版本号，操作不可撤销。
            </p>

            <div class="operation-controls">
              <label for="delete-version">版本号</label>

              <input
                id="delete-version"
                v-model.number="deleteVersionNumber"
                type="number"
                min="1"
                step="1"
                placeholder="输入要删除的版本号"
              />

              <button
                class="danger-button"
                :disabled="!canDeleteVersion"
                @click="handleDeleteVersion"
              >
                {{ deletingVersion ? '删除中...' : '删除版本' }}
              </button>
            </div>
          </section>
        </template>

        <div v-else class="modal-loading">
          暂无文档详情。
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.knowledge-layout {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  min-height: 100%;
  background:
    radial-gradient(
      1000px 480px at 85% -10%,
      rgba(99, 102, 241, 0.07),
      transparent 60%
    ),
    #f6f8fc;
  color: var(--color-slate-800);
}

.sidebar {
  width: 250px;
  min-width: 250px;
  display: flex;
  flex-direction: column;
  padding: 24px 16px;
  background: #111827;
  color: #e5e7eb;
}

.brand {
  display: flex;
  align-items: center;
  gap: 11px;
  margin-bottom: 34px;
  font-size: 17px;
  font-weight: 700;
}

.brand-icon {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  border-radius: 10px;
  background: #6366f1;
  color: white;
}

.nav-button {
  width: 100%;
  padding: 12px 10px;
  margin-bottom: 6px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: #cbd5e1;
  text-align: left;
  cursor: pointer;
}

.nav-button span {
  margin-right: 10px;
}

.nav-button:hover,
.nav-button.active {
  background: #312e81;
  color: white;
}

.sidebar-footer {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: auto;
  padding-top: 18px;
  border-top: 1px solid #374151;
}

.user-avatar {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: #4f46e5;
  color: white;
}

.user-info {
  flex: 1;
}

.user-name {
  font-size: 13px;
}

.user-status {
  margin-top: 3px;
  color: #9ca3af;
  font-size: 11px;
}

.logout-button {
  border: 0;
  background: transparent;
  color: #9ca3af;
  cursor: pointer;
}

.logout-button:hover {
  color: white;
}

.main-panel {
  min-width: 0;
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.topbar {
  min-height: 72px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 0 32px;
  border-bottom: 1px solid var(--color-border);
  background: var(--color-bg);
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

.page-title {
  font-size: 18px;
  font-weight: 700;
  letter-spacing: -0.3px;
  color: var(--color-text-strong);
}

.page-subtitle {
  margin-top: 4px;
  color: var(--color-text-subtle);
  font-size: 12.5px;
}

.content {
  flex: 1;
  overflow-y: auto;
  max-width: 1250px;
  width: 100%;
  margin: 0 auto;
  padding: 28px 36px;
  box-sizing: border-box;
}

.stats-row {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 22px;
}

.stat-card,
.upload-card,
.document-card,
.task-card {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-bg);
  box-shadow: var(--shadow-sm);
}

.stat-card {
  padding: 20px;
  transition:
    transform var(--transition-fast),
    box-shadow var(--transition-fast);
}

.stat-card:hover {
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}

.stat-label {
  color: var(--color-text-muted);
  font-size: 13px;
}

.stat-value {
  margin-top: 10px;
  font-size: 28px;
  font-weight: 700;
  color: var(--color-text-strong);
}

.stat-sub {
  margin-top: 8px;
  color: #94a3b8;
  font-size: 12px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.upload-card,
.document-card,
.task-card {
  padding: 24px;
  margin-bottom: 22px;
}

.section-heading,
.document-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

h2 {
  margin: 0;
  font-size: 17px;
}

.section-heading p,
.document-heading p {
  margin: 7px 0 0;
  color: #94a3b8;
  font-size: 12px;
}

.upload-controls,
.version-controls {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-top: 22px;
}

.file-name {
  min-width: 0;
  flex: 1;
  overflow-wrap: anywhere;
  color: #64748b;
  font-size: 13px;
}

.choose-button,
.refresh-button {
  padding: 9px 15px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-md);
  background: var(--color-bg);
  color: var(--color-slate-600);
  font-weight: 600;
  transition:
    background var(--transition-fast),
    border-color var(--transition-fast);
}

.choose-button:hover:not(:disabled),
.refresh-button:hover:not(:disabled) {
  background: var(--color-slate-100);
}

.upload-button {
  padding: 10px 22px;
  border: 0;
  border-radius: var(--radius-md);
  background: linear-gradient(135deg, #6366f1, #4f46e5);
  color: #fff;
  font-weight: 600;
  box-shadow: var(--shadow-primary-sm);
  transition:
    transform var(--transition-fast),
    filter var(--transition-fast),
    box-shadow var(--transition-fast);
}

.upload-button:hover:not(:disabled) {
  filter: brightness(1.07);
  transform: translateY(-1px);
  box-shadow: var(--shadow-primary);
}

.upload-button:disabled,
.choose-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.upload-hint {
  margin: 14px 0 0;
  color: #94a3b8;
  font-size: 12px;
  line-height: 1.6;
}

.task-message {
  margin-top: 12px;
  padding: 10px 12px;
  border-radius: 8px;
  background: #eff6ff;
  color: #1d4ed8;
  font-size: 12px;
  overflow-wrap: anywhere;
}

/*
 * 全局操作反馈横幅：
 * errorMessage 以前从未在模板中渲染，所有接口失败对用户都表现为
 * 「点了没反应」。现在错误固定醒目展示。
 */
.alert {
  margin-bottom: 16px;
  padding: 11px 14px;
  border-radius: 9px;
  font-size: 13px;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.alert-error {
  border: 1px solid var(--color-danger-100);
  background: var(--color-danger-50);
  color: var(--color-danger-700);
}

.alert-success {
  border: 1px solid var(--color-success-100);
  background: var(--color-success-50);
  color: var(--color-success-700);
}

/* 搜索工具栏 */
.toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 18px;
}

.search-input {
  min-width: 220px;
  flex: 1;
  max-width: 360px;
  padding: 9px 12px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-md);
  background: var(--color-bg);
  color: var(--color-slate-800);
  outline: none;
  font-size: 13px;
  transition:
    border-color var(--transition-fast),
    box-shadow var(--transition-fast);
}

.search-input:focus {
  border-color: var(--color-primary-500);
  box-shadow: 0 0 0 3px rgba(99, 102, 241, 0.14);
}

.filter-hint {
  color: #64748b;
  font-size: 12px;
}

/* 状态徽标 */
.status-badge {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
}

.status-success {
  background: #dcfce7;
  color: #15803d;
}

.status-failure {
  background: #fee2e2;
  color: #b91c1c;
}

.status-pending {
  background: #fef3c7;
  color: #b45309;
}

.status-processing {
  background: #dbeafe;
  color: #1d4ed8;
}

.status-retrying {
  background: #ede9fe;
  color: #6d28d9;
}

.status-unknown {
  background: #f1f5f9;
  color: #64748b;
}

.status-error {
  max-width: 200px;
  margin-top: 5px;
  color: #b91c1c;
  font-size: 11px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.retry-button {
  padding: 6px 12px;
  border: 1px solid #fcd34d;
  border-radius: 6px;
  background: #fffbeb;
  color: #b45309;
  cursor: pointer;
}

.retry-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* 任务面板 */
.task-list {
  display: grid;
  gap: 10px;
  margin-top: 18px;
}

.task-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 6px 14px;
  padding: 13px 14px;
  border: 1px solid #f1f5f9;
  border-radius: 9px;
  background: #fcfdff;
}

.task-main {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 9px;
  min-width: 0;
}

.task-name {
  color: #334155;
  font-size: 13px;
  font-weight: 600;
  overflow-wrap: anywhere;
}

.task-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  color: #94a3b8;
  font-size: 11px;
}

.task-error {
  grid-column: 1 / -1;
  color: #b91c1c;
  font-size: 12px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.task-row > .retry-button {
  grid-row: 1;
  grid-column: 2;
  align-self: center;
}

/* 版本列表 */
.version-list {
  display: grid;
  gap: 8px;
  margin-top: 14px;
}

.version-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 13px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: white;
  font-size: 13px;
}

.version-item.current {
  border-color: #a5b4fc;
  background: #eef2ff;
}

.version-meta {
  margin-left: 9px;
  color: #94a3b8;
  font-size: 11px;
}

.version-current {
  color: #4f46e5;
  font-size: 11px;
  font-weight: 700;
}

.empty-inline {
  margin-top: 12px;
  padding: 12px 0;
  color: #94a3b8;
  font-size: 12px;
}

/* Chunk 列表 */
.chunk-list {
  display: grid;
  gap: 10px;
  margin-top: 14px;
}

.chunk-item {
  padding: 12px 14px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: white;
}

.chunk-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 9px;
  margin-bottom: 8px;
}

.chunk-index {
  color: #4f46e5;
  font-size: 11px;
  font-weight: 700;
}

.chunk-pos {
  color: #94a3b8;
  font-size: 11px;
}

.chunk-body {
  color: #334155;
  font-size: 13px;
  line-height: 1.8;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.chunk-list > .choose-button {
  justify-self: start;
}

.success-banner,
.error-banner {
  margin-bottom: 16px;
  padding: 12px 15px;
  border-radius: 8px;
  font-size: 13px;
  overflow-wrap: anywhere;
}

.success-banner {
  background: #f0fdf4;
  color: #15803d;
}

.error-banner {
  background: #fef2f2;
  color: #dc2626;
}

.total-label {
  color: #64748b;
  font-size: 12px;
}

.table-wrapper {
  margin-top: 22px;
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  font-size: 13px;
}

th {
  padding: 13px 12px;
  background: var(--color-slate-50);
  color: var(--color-text-muted);
  font-weight: 600;
  font-size: 12px;
  letter-spacing: 0.3px;
  white-space: nowrap;
}

td {
  padding: 14px 12px;
  border-bottom: 1px solid var(--color-slate-100);
  color: var(--color-slate-600);
}

.document-link {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--color-primary);
  font-weight: 600;
  text-align: left;
  cursor: pointer;
  transition: color var(--transition-fast);
}

.document-link:hover {
  color: var(--color-primary-700);
  text-decoration: underline;
}

.document-id {
  max-width: 180px;
  overflow-wrap: anywhere;
  color: #94a3b8;
  font-size: 11px;
}

.row-actions {
  display: flex;
  gap: 8px;
}

.detail-button,
.delete-button {
  padding: 6px 12px;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  background: white;
  color: #475569;
  cursor: pointer;
}

.delete-button {
  border-color: #fecaca;
  color: #dc2626;
}

.delete-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.file-button,
.backfill-button {
  padding: 6px 12px;
  border: 1px solid #c7d2fe;
  border-radius: 6px;
  background: #eef2ff;
  color: #4338ca;
  cursor: pointer;
}

.backfill-button {
  border-color: #d1d5db;
  background: #f8fafc;
  color: #334155;
}

.file-button:hover:not(:disabled),
.backfill-button:hover:not(:disabled) {
  filter: brightness(0.97);
}

.file-button:disabled,
.backfill-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.detail-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 14px;
}

.inline-message {
  margin-top: 10px;
  padding: 9px 12px;
  border-radius: 8px;
  background: #f8fafc;
  color: #475569;
  font-size: 12px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.empty-state {
  padding: 55px 15px;
  text-align: center;
  color: #94a3b8;
  font-size: 13px;
}

.empty-icon {
  font-size: 34px;
  color: #c7d2fe;
}

.empty-state h3 {
  margin: 14px 0 8px;
  color: #475569;
  font-size: 16px;
}

.empty-state p {
  margin: 0;
}

.pagination {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 16px;
  margin-top: 20px;
  color: #64748b;
  font-size: 12px;
}

.pagination button {
  padding: 7px 12px;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  background: white;
  color: #475569;
  cursor: pointer;
}

.pagination button:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

/* 详情弹窗 */

.modal-mask {
  position: fixed;
  inset: 0;
  z-index: 100;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: rgba(15, 23, 42, 0.5);
  backdrop-filter: blur(4px);
  -webkit-backdrop-filter: blur(4px);
  animation: fade-in 0.2s var(--ease-out);
}

.detail-modal {
  width: min(760px, 100%);
  max-height: 90vh;
  overflow-y: auto;
  padding: 26px;
  border-radius: var(--radius-xl);
  background: var(--color-bg);
  box-shadow: var(--shadow-xl);
  animation: slide-up 0.3s var(--ease-out);
}

.modal-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding-bottom: 18px;
  border-bottom: 1px solid #e5e7eb;
}

.modal-header p {
  margin: 7px 0 0;
  color: #94a3b8;
  font-size: 12px;
}

.close-button {
  width: 32px;
  height: 32px;
  border: 0;
  border-radius: var(--radius-md);
  background: var(--color-slate-100);
  color: var(--color-text-muted);
  font-size: 22px;
  line-height: 1;
  transition:
    background var(--transition-fast),
    color var(--transition-fast);
}

.close-button:hover {
  background: var(--color-danger-100);
  color: var(--color-danger-600);
}

.modal-loading {
  padding: 45px 10px;
  color: #64748b;
  text-align: center;
}

.detail-section {
  padding: 22px 0;
  border-bottom: 1px solid #e5e7eb;
}

.detail-section:last-child {
  border-bottom: 0;
}

.detail-section h3 {
  margin: 0;
  font-size: 14px;
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
  margin-top: 18px;
}

.detail-field {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.detail-field span {
  color: #94a3b8;
  font-size: 12px;
}

.detail-field strong {
  color: #334155;
  font-size: 13px;
  font-weight: 500;
}

.breakable {
  overflow-wrap: anywhere;
}

.section-description {
  margin: 8px 0 0;
  color: #94a3b8;
  font-size: 12px;
  line-height: 1.6;
}

.operation-controls {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
}

.operation-controls label {
  color: #64748b;
  font-size: 12px;
  white-space: nowrap;
}

.operation-controls input {
  width: 150px;
  padding: 9px 10px;
  border: 1px solid #cbd5e1;
  border-radius: 7px;
  outline: none;
}

.operation-controls input:focus {
  border-color: #818cf8;
}

.operation-button,
.danger-button {
  padding: 9px 16px;
  border: 0;
  border-radius: var(--radius-md);
  background: linear-gradient(135deg, #6366f1, #4f46e5);
  color: #fff;
  font-weight: 600;
  box-shadow: var(--shadow-primary-sm);
  cursor: pointer;
  white-space: nowrap;
}

.operation-button:hover:not(:disabled) {
  filter: brightness(1.07);
}

.danger-button {
  background: linear-gradient(135deg, #ef4444, #dc2626);
  box-shadow: 0 6px 16px -6px rgba(220, 38, 38, 0.45);
}

.operation-button:disabled,
.danger-button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.danger-section h3 {
  color: #b91c1c;
}

@media (max-width: 760px) {
  .sidebar {
    display: none;
  }

  .topbar {
    padding: 0 18px;
  }

  .content {
    padding: 18px 14px;
  }

  .upload-controls,
  .version-controls,
  .operation-controls {
    align-items: stretch;
    flex-direction: column;
  }

  .operation-controls input {
    width: 100%;
  }

  .stats-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .task-row {
    grid-template-columns: 1fr;
  }

  .task-row > .retry-button {
    grid-row: auto;
    grid-column: auto;
    justify-self: start;
  }

  .detail-grid {
    grid-template-columns: 1fr;
  }

  .detail-modal {
    padding: 18px;
  }

  .modal-mask {
    padding: 12px;
  }
}
</style>

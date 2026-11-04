
import request from '../utils/request'
import { API_BASE_URL } from '../utils/apiBase'
import { authFetch } from '../utils/authFetch'

export interface DocumentItem {
  document_id: string
  file_name: string
  file_hash: string
  version: number
  chunk_count: number
  file_type?: string
  file_size?: number | null
  status?: string | null
  status_message?: string | null
  error_message?: string | null
  task_id?: string | null
  uploaded_at?: string | null
  has_original_file?: boolean
}

export interface DocumentListResponse {
  documents: DocumentItem[]
  total: number
}

export interface UploadResponse {
  task_id: string
  file_name: string
  status: string
  message?: string
}

export interface DocumentTask {
  task_id: string
  file_name: string
  status: string
  status_message?: string | null
  document_id?: string | null
  chunk_count?: number | null
  file_size?: number | null
  error_message?: string | null
  created_at?: string | null
  started_at?: string | null
  finished_at?: string | null
  updated_at?: string | null
}

export interface OriginalFileInfo {
  version: number
  file_name: string
  file_size?: number | null
}

export interface DocumentDetail extends DocumentItem {
  created_at?: string | null
  updated_at?: string | null
  metadata?: Record<string, unknown>
  /** 当前版本是否保留了原始文件 */
  original_file?: OriginalFileInfo | null
  /** 仍保留原始文件的版本号（可能不含当前版本） */
  available_original_versions?: number[]
}

export interface DocumentOperationResponse {
  document_id: string
  file_name?: string
  file_hash?: string
  version?: number
  chunk_count?: number
  affected_chunks?: number
  message?: string
  status?: string
}

export interface ChunkItem {
  chunk_id?: string | null
  chunk_index?: number | null
  content?: string | null
  document_id?: string | null
  version?: number | string | null
  file_name?: string | null
  page_number?: number | null
  paragraph_index?: number | null
  char_start?: number | null
  char_end?: number | null
  section_path?: string | null
  content_type?: string | null
  /** exact：来自原始切分；reconstructed：由 Chunk 重建文本估算 */
  position_accuracy?: 'exact' | 'reconstructed' | null
}

export interface DocumentChunksResponse {
  document_id: string
  version: number | null
  total: number
  chunks: ChunkItem[]
}

export interface UploadLimits {
  max_upload_size_mb: number
  allowed_extensions: string[]
}

export interface DocumentStats {
  document_count: number
  chunk_count: number
  status_counts: Record<string, number>
  file_type_counts: Record<string, number>
  recent_uploads: DocumentItem[]
  upload_limits?: UploadLimits
}

export interface DocumentVersion {
  document_id: string
  file_name: string
  file_hash: string
  version: number
  chunk_count: number
}

export interface DocumentVersionsResponse {
  document_id: string
  current_version: number
  versions: DocumentVersion[]
}

export interface TaskListResponse {
  tasks: DocumentTask[]
  total: number
}

export async function getDocuments(
  limit = 50,
  offset = 0,
  search?: string,
): Promise<DocumentListResponse> {
  const result = await request.get('/documents', {
    params: {
      limit,
      offset,
      ...(search ? { search } : {}),
    },
  })

  return result as unknown as DocumentListResponse
}

export async function uploadDocument(
  file: File,
): Promise<UploadResponse> {
  const formData = new FormData()
  formData.append('file', file)

  const result = await request.post('/documents/upload', formData, {
    timeout: 120000,
  })

  return result as unknown as UploadResponse
}

export async function getDocumentDetail(
  documentId: string,
): Promise<DocumentDetail> {
  const result = await request.get(
    `/documents/${encodeURIComponent(documentId)}`,
  )

  return result as unknown as DocumentDetail
}

export async function updateDocumentVersion(
  documentId: string,
  file: File,
): Promise<DocumentOperationResponse> {
  const formData = new FormData()
  formData.append('file', file)

  const result = await request.post(
    `/documents/${encodeURIComponent(documentId)}/update`,
    formData,
    { timeout: 120000 },
  )

  return result as unknown as DocumentOperationResponse
}

export async function rollbackDocumentVersion(
  documentId: string,
  targetVersion: number,
): Promise<DocumentOperationResponse> {
  const result = await request.post(
    `/documents/${encodeURIComponent(documentId)}/rollback`,
    null,
    {
      params: {
        target_version: targetVersion,
      },
    },
  )

  return result as unknown as DocumentOperationResponse
}

export async function deleteDocumentVersion(
  documentId: string,
  version: number,
): Promise<DocumentOperationResponse> {
  const result = await request.delete(
    `/documents/${encodeURIComponent(documentId)}/versions/${version}`,
  )

  return result as unknown as DocumentOperationResponse
}

export async function deleteDocument(
  documentId: string,
): Promise<void> {
  await request.delete(
    `/documents/${encodeURIComponent(documentId)}`,
  )
}

export async function getDocumentTask(
  taskId: string,
): Promise<DocumentTask> {
  const result = await request.get(
    `/tasks/${encodeURIComponent(taskId)}`,
  )

  return result as unknown as DocumentTask
}

export async function getDocumentChunks(
  documentId: string,
  version?: number | null,
): Promise<DocumentChunksResponse> {
  const result = await request.get(
    `/documents/${encodeURIComponent(documentId)}/chunks`,
    {
      params: {
        ...(version ? { version } : {}),
      },
    },
  )

  return result as unknown as DocumentChunksResponse
}

export async function getDocumentStats(): Promise<DocumentStats> {
  const result = await request.get('/documents/stats/summary')

  return result as unknown as DocumentStats
}

export async function getDocumentVersions(
  documentId: string,
): Promise<DocumentVersionsResponse> {
  const result = await request.get(
    `/documents/${encodeURIComponent(documentId)}/versions`,
  )

  return result as unknown as DocumentVersionsResponse
}

export async function getTasks(
  limit = 20,
  offset = 0,
  status?: string,
): Promise<TaskListResponse> {
  const result = await request.get('/tasks', {
    params: {
      limit,
      offset,
      ...(status ? { task_status: status } : {}),
    },
  })

  return result as unknown as TaskListResponse
}

export async function retryTask(
  taskId: string,
): Promise<DocumentOperationResponse> {
  const result = await request.post(
    `/tasks/${encodeURIComponent(taskId)}/retry`,
  )

  return result as unknown as DocumentOperationResponse
}

export interface BackfillMetadataResult {
  document_id: string
  version?: number
  status: string
  dry_run?: boolean
  chunk_count?: number
  updated_chunks?: number
  skipped_chunks?: number
  reconstructed_length?: number
  version_count?: number
  message?: string
  samples?: Array<{ chunk_id: string; patch: Record<string, unknown> }>
}

/**
 * 回填历史文档的定位元数据。
 *
 * 只补齐缺失的 char_start / char_end / paragraph_index 等字段，
 * 不会覆盖已有精确值，可重复调用。
 */
export async function backfillDocumentMetadata(
  documentId: string,
  options: {
    version?: number | null
    allVersions?: boolean
    dryRun?: boolean
  } = {},
): Promise<BackfillMetadataResult> {
  const result = await request.post(
    `/documents/${encodeURIComponent(documentId)}/metadata/backfill`,
    null,
    {
      params: {
        ...(options.version ? { version: options.version } : {}),
        ...(options.allVersions ? { all_versions: true } : {}),
        ...(options.dryRun ? { dry_run: true } : {}),
      },
    },
  )

  return result as unknown as BackfillMetadataResult
}

/**
 * 拉取原始文件并以新标签页打开（或直接下载）。
 *
 * 用 blob 方式携带 Authorization 头，避免把 token 放进 URL。
 */
export async function openDocumentFile(
  documentId: string,
  options: {
    version?: number | null
    download?: boolean
    fileName?: string
  } = {},
): Promise<void> {
  const baseURL = API_BASE_URL

  const params = new URLSearchParams()

  if (options.version) {
    params.set('version', String(options.version))
  }

  if (options.download) {
    params.set('download', 'true')
  }

  const query = params.toString()

  const response = await authFetch(
    `${baseURL}/documents/${encodeURIComponent(documentId)}/file${
      query ? `?${query}` : ''
    }`,
  )

  if (!response.ok) {
    let message = `打开原文失败：${response.status}`

    try {
      const data = await response.json()

      message = data?.error?.message || data?.detail || message
    } catch {
      // 返回体不是 JSON 时沿用默认提示
    }

    const error = new Error(message) as Error & { status?: number }

    error.status = response.status

    throw error
  }

  const blob = await response.blob()
  const url = URL.createObjectURL(blob)

  const link = document.createElement('a')

  link.href = url
  link.rel = 'noopener'

  if (options.download) {
    link.download = options.fileName || 'document'
  } else {
    link.target = '_blank'
  }

  document.body.appendChild(link)
  link.click()
  link.remove()

  // 延迟释放，避免链接尚未加载完成就被回收
  window.setTimeout(() => URL.revokeObjectURL(url), 60000)
}

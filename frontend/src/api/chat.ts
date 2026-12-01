
import request from '../utils/request'
import { API_BASE_URL } from '../utils/apiBase'
import { authFetch } from '../utils/authFetch'
import { redirectToLogin } from '../utils/authSession'

export interface ChatRequest {
  question: string
  conversation_id?: string | null
  top_k?: number
}

export interface Source {
  citation_id?: number
  citation?: string
  chunk_id?: string
  document_id?: string
  version?: number | string
  file_name?: string
  content?: string
  similarity?: number
  keyword_score?: number
  hybrid_score?: number
  rerank_score?: number
  rerank_rank?: number
  chunk_index?: number
  page_number?: number | null
  paragraph_index?: number | null
  char_start?: number | null
  char_end?: number | null
  section_path?: string | null
}

export interface RetrievalStats {
  candidate_k?: number | null
  vector_candidates?: number
  keyword_candidates?: number
  fused_candidates?: number
  dedup_removed?: number
  retrieved_count?: number
  reranked_count?: number
  context_count?: number
  final_top_n?: number | null
  retrieve_top_k?: number | null
  rerank_failed?: boolean
  min_similarity?: number | null
  retrieval_elapsed_ms?: number | null
  retrieval_query?: string | null
  query_rewrite_applied?: boolean
}

export interface QueryRewriteInfo {
  original_query?: string
  rewritten_query?: string
  rewrite_applied?: boolean
  rewrite_error?: string | null
}

export interface ChatResponse {
  answer: string
  conversation_id?: string | null
  sources: Source[]
  grounded?: boolean
  no_evidence?: boolean
  invalid_citations?: number[]
  query_rewrite?: QueryRewriteInfo
  retrieval_stats?: RetrievalStats
}

export interface StreamEvent {
  type?: string
  content?: string
  conversation_id?: string
  answer?: string
  sources?: Source[]
  error?: {
    code?: string
    message?: string
  }
  partial_answer?: string
  grounded?: boolean
  no_evidence?: boolean
  invalid_citations?: number[]
  query_rewrite?: QueryRewriteInfo
  retrieval_stats?: RetrievalStats
  [key: string]: unknown
}

/**
 * 普通问答接口
 */
export async function askQuestion(
  data: ChatRequest,
): Promise<ChatResponse> {
  const result = await request.post('/chat', data)
  return result as unknown as ChatResponse
}

/**
 * SSE 流式问答接口
 */
export async function streamQuestion(
  data: ChatRequest,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const baseURL = API_BASE_URL

  const response = await authFetch(`${baseURL}/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify(data),
    signal,
  })

  if (response.status === 401) {
    redirectToLogin()
    throw new Error('登录状态已失效，请重新登录')
  }

  if (!response.ok) {
    const rawText = await response.text()
    let message = rawText

    if (rawText) {
      try {
        const parsed = JSON.parse(rawText) as {
          detail?: string | Array<{ msg?: string }>
          error?: { message?: string }
          message?: string
        }

        if (typeof parsed.error?.message === 'string' && parsed.error.message) {
          message = parsed.error.message
        } else if (typeof parsed.detail === 'string' && parsed.detail) {
          message = parsed.detail
        } else if (Array.isArray(parsed.detail) && parsed.detail[0]?.msg) {
          message = parsed.detail[0].msg
        } else if (typeof parsed.message === 'string' && parsed.message) {
          message = parsed.message
        }
      } catch {
        // 非 JSON 响应直接保留原文本
      }
    }

    throw new Error(message || `请求失败：${response.status}`)
  }

  if (!response.body) {
    throw new Error('当前浏览器不支持流式响应')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')

  let buffer = ''

  function processFrame(frame: string) {
    if (!frame.trim()) return

    let eventType = ''
    const dataLines: string[] = []

    for (const line of frame.split(/\r?\n/)) {
      if (line.startsWith('event:')) {
        eventType = line.slice(6).trim()
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim())
      }
    }

    if (dataLines.length === 0) return

    const rawData = dataLines.join('\n')

    try {
      const event = JSON.parse(rawData) as StreamEvent

      if (!event.type && eventType) {
        event.type = eventType
      }

      onEvent(event)
    } catch {
      console.warn('无法解析 SSE 消息：', rawData)
    }
  }

  try {
    while (true) {
      const { value, done } = await reader.read()

      if (done) break

      buffer += decoder.decode(value, { stream: true })

      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = frames.pop() ?? ''

      for (const frame of frames) {
        processFrame(frame)
      }
    }

    buffer += decoder.decode()

    if (buffer.trim()) {
      processFrame(buffer)
    }
  } finally {
    reader.releaseLock()
  }
}

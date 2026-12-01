import request from '../utils/request'
import { API_BASE_URL } from '../utils/apiBase'
import { authFetch } from '../utils/authFetch'
import { redirectToLogin } from '../utils/authSession'

export interface AgentToolInfo {
  name: string
  description: string
  read_only: boolean
  parameters: Record<string, unknown>
}

export interface AgentStep {
  index: number
  tool: string
  arguments: Record<string, unknown>
  status: 'success' | 'error' | string
  summary: string
  duration_ms: number
  error?: string | null
}

export interface AgentEvent {
  type?: string
  state?: string
  step?: number
  tool?: string
  arguments?: Record<string, unknown>
  status?: string
  summary?: string
  error?: string | { code?: string; message?: string } | null
  duration_ms?: number
  content?: string
  answer?: string
  steps?: AgentStep[]
  tool_calls?: number
  elapsed_ms?: number
  stopped_reason?: string
  max_steps?: number
  tools?: string[]
  [key: string]: unknown
}

export async function getAgentTools(): Promise<AgentToolInfo[]> {
  const result = await request.get('/agent/tools')

  return ((result as unknown as { tools?: AgentToolInfo[] }).tools) || []
}

/**
 * SSE 流式执行 Agent。
 *
 * 通过 signal 支持前端中止：
 * abort 后 fetch 抛出 AbortError，由调用方识别并停止 UI 状态。
 */
export async function streamAgent(
  question: string,
  onEvent: (event: AgentEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const baseURL = API_BASE_URL

  const response = await authFetch(`${baseURL}/agent/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify({ question }),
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
        } else if (
          Array.isArray(parsed.detail) &&
          parsed.detail[0]?.msg
        ) {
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

    const dataLines: string[] = []

    for (const line of frame.split(/\r?\n/)) {
      if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim())
      }
    }

    if (dataLines.length === 0) return

    const rawData = dataLines.join('\n')

    try {
      onEvent(JSON.parse(rawData) as AgentEvent)
    } catch {
      console.warn('无法解析 Agent SSE 消息：', rawData)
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

import { computed, ref } from 'vue'
import { getAgentTools, streamAgent } from '../api/agent'
import type { AgentEvent, AgentStep, AgentToolInfo } from '../api/agent'

export type AgentRunState =
  | 'idle'
  | 'thinking'
  | 'tool'
  | 'summarizing'
  | 'done'
  | 'error'
  | 'aborted'

export interface AgentRunRecord {
  id: string
  question: string
  state: Exclude<AgentRunState, 'idle'>
  steps: AgentStep[]
  answer: string
  errorMessage: string
  elapsedMs: number
  toolCalls: number
  stoppedReason: string
  createdAt: number
}

const MAX_SAVED_RUNS = 20
const STORAGE_PREFIX = 'knowledgemate:agent_runs:'

export const draftQuestion = ref('')
export const runs = ref<AgentRunRecord[]>([])
export const activeRunId = ref<string | null>(null)
export const runningRunId = ref<string | null>(null)
export const tools = ref<AgentToolInfo[]>([])
export const toolsLoading = ref(false)
export const hasUnreadCompletion = ref(false)

let currentUserKey = ''
let toolsLoaded = false
let controller: AbortController | null = null
let elapsedTimer: number | null = null
let runStartedAt = 0
let agentViewActive = false

export const activeRun = computed<AgentRunRecord | null>(() => {
  if (!activeRunId.value) return null
  return runs.value.find((item) => item.id === activeRunId.value) ?? null
})

export const isAgentRunning = computed(() => runningRunId.value !== null)

export const isActiveRunRunning = computed(
  () =>
    runningRunId.value !== null && activeRunId.value === runningRunId.value,
)

function getUserKey(): string {
  try {
    return localStorage.getItem('username') || '__anonymous__'
  } catch {
    return '__anonymous__'
  }
}

function getStorageKey(userKey: string): string {
  return `${STORAGE_PREFIX}${userKey}`
}

function isTerminalState(state: AgentRunRecord['state']): boolean {
  return state === 'done' || state === 'error' || state === 'aborted'
}

function persistRuns(): void {
  if (!currentUserKey) return

  try {
    // 仅持久化已结束的任务；运行中的任务在内存里实时保持
    const serializable = runs.value
      .filter((item) => isTerminalState(item.state))
      .slice(0, MAX_SAVED_RUNS)

    sessionStorage.setItem(
      getStorageKey(currentUserKey),
      JSON.stringify(serializable),
    )
  } catch {
    // sessionStorage 不可用或配额满时忽略，不影响内存态
  }
}

function loadPersistedRuns(userKey: string): AgentRunRecord[] {
  try {
    const raw = sessionStorage.getItem(getStorageKey(userKey))
    if (!raw) return []

    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []

    return parsed
      .filter(
        (item): item is AgentRunRecord =>
          Boolean(item) &&
          typeof item.id === 'string' &&
          typeof item.question === 'string' &&
          typeof item.state === 'string',
      )
      .slice(0, MAX_SAVED_RUNS)
  } catch {
    return []
  }
}

function clearElapsedTimer(): void {
  if (elapsedTimer !== null) {
    window.clearInterval(elapsedTimer)
    elapsedTimer = null
  }
}

function startElapsedTimer(run: AgentRunRecord): void {
  clearElapsedTimer()
  runStartedAt = performance.now()
  elapsedTimer = window.setInterval(() => {
    if (runningRunId.value !== run.id) {
      clearElapsedTimer()
      return
    }
    const localElapsed = Math.round(performance.now() - runStartedAt)
    if (localElapsed > run.elapsedMs) {
      run.elapsedMs = localElapsed
    }
  }, 200)
}

function finalizePendingSteps(
  run: AgentRunRecord,
  targetStatus: 'error' | 'aborted',
  summary: string,
): void {
  for (const step of run.steps) {
    if (step.status === 'running') {
      step.status = targetStatus
      step.summary = summary
    }
  }
}

function findRun(runId: string): AgentRunRecord | undefined {
  return runs.value.find((item) => item.id === runId)
}

function handleRunEvent(runId: string, event: AgentEvent): void {
  const run = findRun(runId)
  if (!run) return

  switch (event.type) {
    case 'start':
      run.elapsedMs = 0
      break

    case 'status':
      if (event.state === 'thinking') {
        run.state = 'thinking'
      } else if (event.state === 'summarizing') {
        run.state = 'summarizing'
      }

      if (typeof event.elapsed_ms === 'number') {
        run.elapsedMs = event.elapsed_ms
      }
      break

    case 'tool_start':
      run.state = 'tool'
      run.steps.push({
        index: event.step ?? run.steps.length + 1,
        tool: event.tool || '未知工具',
        arguments: event.arguments || {},
        status: 'running',
        summary: '执行中…',
        duration_ms: 0,
      })
      break

    case 'tool_end': {
      const step = [...run.steps]
        .reverse()
        .find(
          (item) =>
            item.tool === event.tool &&
            item.index === (event.step ?? item.index) &&
            item.status === 'running',
        )

      if (step) {
        step.status = event.status === 'error' ? 'error' : 'success'
        step.summary = event.summary || ''
        step.duration_ms = event.duration_ms ?? 0
        step.error =
          typeof event.error === 'string' ? event.error : null
      }

      run.toolCalls += 1
      if (typeof event.elapsed_ms === 'number') {
        run.elapsedMs = event.elapsed_ms
      }
      break
    }

    case 'token':
      if (typeof event.content === 'string') {
        run.answer += event.content
      }
      break

    case 'done':
      if (typeof event.answer === 'string') {
        run.answer = event.answer
      }

      if (Array.isArray(event.steps)) {
        run.steps = event.steps
      }

      run.toolCalls = event.tool_calls ?? run.steps.length
      if (typeof event.elapsed_ms === 'number') {
        run.elapsedMs = event.elapsed_ms
      }
      run.stoppedReason = event.stopped_reason || ''
      run.state = 'done'
      break

    case 'error': {
      const message =
        typeof event.error === 'string'
          ? event.error
          : event.error?.message || '智能助手执行失败'

      finalizePendingSteps(run, 'error', '执行失败')
      run.errorMessage = message
      run.state = 'error'
      break
    }

    default:
      break
  }
}

/**
 * 同步当前登录用户作用域：切换账号时自动中止旧任务并隔离历史记录。
 */
export function ensureAgentUserScope(): void {
  const userKey = getUserKey()

  if (currentUserKey === userKey) {
    return
  }

  if (controller) {
    controller.abort()
    controller = null
  }
  clearElapsedTimer()

  currentUserKey = userKey
  runningRunId.value = null
  hasUnreadCompletion.value = false
  toolsLoaded = false
  tools.value = []
  draftQuestion.value = ''

  const restored = loadPersistedRuns(userKey)
  runs.value = restored
  activeRunId.value = restored[0]?.id ?? null
}

export function setAgentViewActive(active: boolean): void {
  agentViewActive = active
  if (active) {
    hasUnreadCompletion.value = false
  }
}

export async function loadAgentTools(force = false): Promise<void> {
  ensureAgentUserScope()

  if (toolsLoaded && !force && tools.value.length > 0) {
    return
  }

  toolsLoading.value = true

  try {
    tools.value = await getAgentTools()
    toolsLoaded = true
  } catch (error) {
    console.warn('加载工具清单失败：', error)
  } finally {
    toolsLoading.value = false
  }
}

export async function startAgentRun(customQuestion?: string): Promise<void> {
  ensureAgentUserScope()

  const text = (customQuestion ?? draftQuestion.value).trim()
  if (!text || runningRunId.value !== null) return

  const runId = `agent-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
  const record: AgentRunRecord = {
    id: runId,
    question: text,
    state: 'thinking',
    steps: [],
    answer: '',
    errorMessage: '',
    elapsedMs: 0,
    toolCalls: 0,
    stoppedReason: '',
    createdAt: Date.now(),
  }

  runs.value.unshift(record)
  if (runs.value.length > MAX_SAVED_RUNS) {
    runs.value = runs.value.slice(0, MAX_SAVED_RUNS)
  }

  activeRunId.value = runId
  runningRunId.value = runId
  hasUnreadCompletion.value = false

  if (customQuestion === undefined) {
    draftQuestion.value = ''
  }

  const runRef = findRun(runId)
  if (!runRef) return

  const activeController = new AbortController()
  controller = activeController
  startElapsedTimer(runRef)

  try {
    await streamAgent(
      text,
      (event) => handleRunEvent(runId, event),
      activeController.signal,
    )

    // 流正常结束但未收到 done / error（如代理超时或服务重启）
    if (!isTerminalState(runRef.state)) {
      finalizePendingSteps(runRef, 'error', '连接中断')
      runRef.errorMessage = runRef.answer
        ? '流式连接意外中断，以上为已收到的部分回答。'
        : '流式连接意外中断，未收到完整结果，请重试。'
      runRef.state = 'error'
    }
  } catch (error) {
    if ((error as Error).name === 'AbortError') {
      finalizePendingSteps(runRef, 'aborted', '已中止')
      runRef.state = 'aborted'
    } else {
      finalizePendingSteps(runRef, 'error', '执行失败')
      runRef.errorMessage =
        error instanceof Error ? error.message : '智能助手执行失败'
      runRef.state = 'error'
    }
  } finally {
    if (controller === activeController) {
      controller = null
    }
    if (runningRunId.value === runId) {
      runningRunId.value = null
    }
    clearElapsedTimer()
    persistRuns()

    // 若用户此时已切到其他模块且仍处于当前登录会话（非中止/退出触发），点亮侧边栏完成提醒
    if (!agentViewActive && currentUserKey && runRef.state !== 'aborted') {
      hasUnreadCompletion.value = true
    }
  }
}

export function stopAgentRun(): void {
  controller?.abort()
}

export function selectAgentRun(runId: string | null): void {
  activeRunId.value = runId
}

export function deleteAgentRun(runId: string): void {
  if (runningRunId.value === runId) return

  const index = runs.value.findIndex((item) => item.id === runId)
  if (index === -1) return

  runs.value.splice(index, 1)

  if (activeRunId.value === runId) {
    activeRunId.value = runs.value[index]?.id ?? runs.value[index - 1]?.id ?? null
  }

  persistRuns()
}

export function clearFinishedAgentRuns(): void {
  const activeRunning = runningRunId.value
    ? findRun(runningRunId.value) ?? null
    : null

  runs.value = activeRunning ? [activeRunning] : []
  activeRunId.value = activeRunning ? activeRunning.id : null
  persistRuns()
}

/** 退出登录时调用：中止运行中的任务并彻底清空本地状态。 */
export function resetAgentStore(): void {
  if (controller) {
    controller.abort()
    controller = null
  }
  clearElapsedTimer()

  if (currentUserKey) {
    try {
      sessionStorage.removeItem(getStorageKey(currentUserKey))
    } catch {
      // ignore
    }
  }

  currentUserKey = ''
  toolsLoaded = false
  draftQuestion.value = ''
  runs.value = []
  activeRunId.value = null
  runningRunId.value = null
  tools.value = []
  toolsLoading.value = false
  hasUnreadCompletion.value = false
}

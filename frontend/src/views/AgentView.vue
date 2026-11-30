
<script setup lang="ts">
import AppIcon from '../components/AppIcon.vue'
import { computed, onMounted, ref } from 'vue'
import { getAgentTools, streamAgent } from '../api/agent'
import type { AgentEvent, AgentStep, AgentToolInfo } from '../api/agent'

type RunState =
  | 'idle'
  | 'thinking'
  | 'tool'
  | 'summarizing'
  | 'done'
  | 'error'
  | 'aborted'

const question = ref('')
const running = ref(false)
const state = ref<RunState>('idle')
const steps = ref<AgentStep[]>([])
const answer = ref('')
const errorMessage = ref('')
const elapsedMs = ref(0)
const toolCalls = ref(0)
const stoppedReason = ref('')
const tools = ref<AgentToolInfo[]>([])
const toolsLoading = ref(false)

const composer = ref<HTMLTextAreaElement | null>(null)

let controller: AbortController | null = null

const examples = [
  '我的知识库里有哪些文档？',
  '总结一下知识库中关于配置的说明',
  '默认端口是多少？给出出处',
]

const statusText = computed(() => {
  switch (state.value) {
    case 'thinking':
      return '正在理解问题并规划步骤'
    case 'tool':
      return '正在执行工具'
    case 'summarizing':
      return '正在汇总结果'
    case 'done':
      return '已完成'
    case 'aborted':
      return '已中止'
    case 'error':
      return '执行失败'
    default:
      return '等待提问'
  }
})

const canSend = computed(
  () => question.value.trim().length > 0 && !running.value,
)

onMounted(loadTools)

async function loadTools() {
  toolsLoading.value = true

  try {
    tools.value = await getAgentTools()
  } catch (error) {
    console.warn('加载工具清单失败：', error)
  } finally {
    toolsLoading.value = false
  }
}

function useExample(text: string) {
  question.value = text
  composer.value?.focus()
}

function handleToolStart(event: AgentEvent) {
  state.value = 'tool'

  steps.value.push({
    index: event.step ?? steps.value.length + 1,
    tool: event.tool || '未知工具',
    arguments: event.arguments || {},
    status: 'running',
    summary: '执行中…',
    duration_ms: 0,
  })
}

function handleToolEnd(event: AgentEvent) {
  const step = [...steps.value]
    .reverse()
    .find(
      (item) =>
        item.tool === event.tool &&
        item.index === (event.step ?? item.index) &&
        item.status === 'running',
    )

  if (!step) return

  step.status = event.status === 'error' ? 'error' : 'success'
  step.summary = event.summary || ''
  step.duration_ms = event.duration_ms ?? 0
  step.error =
    typeof event.error === 'string' ? event.error : null

  elapsedMs.value = event.elapsed_ms ?? elapsedMs.value
}

function handleEvent(event: AgentEvent) {
  switch (event.type) {
    case 'start':
      elapsedMs.value = 0
      break

    case 'status':
      if (event.state === 'thinking') {
        state.value = 'thinking'
      } else if (event.state === 'summarizing') {
        state.value = 'summarizing'
      }

      elapsedMs.value = event.elapsed_ms ?? elapsedMs.value
      break

    case 'tool_start':
      handleToolStart(event)
      break

    case 'tool_end':
      handleToolEnd(event)
      break

    case 'token':
      if (typeof event.content === 'string') {
        answer.value += event.content
      }
      break

    case 'done':
      if (typeof event.answer === 'string') {
        answer.value = event.answer
      }

      if (Array.isArray(event.steps)) {
        steps.value = event.steps
      }

      toolCalls.value = event.tool_calls ?? steps.value.length
      elapsedMs.value = event.elapsed_ms ?? elapsedMs.value
      stoppedReason.value = event.stopped_reason || ''
      state.value = 'done'
      break

    case 'error': {
      const message =
        typeof event.error === 'string'
          ? event.error
          : event.error?.message || '智能助手执行失败'

      errorMessage.value = message
      state.value = 'error'
      break
    }

    default:
      break
  }
}

async function runAgent() {
  if (!canSend.value) return

  running.value = true
  state.value = 'thinking'
  steps.value = []
  answer.value = ''
  errorMessage.value = ''
  elapsedMs.value = 0
  toolCalls.value = 0
  stoppedReason.value = ''

  controller = new AbortController()

  try {
    await streamAgent(question.value.trim(), handleEvent, controller.signal)
  } catch (error) {
    if ((error as Error).name === 'AbortError') {
      state.value = 'aborted'
      return
    }

    errorMessage.value =
      error instanceof Error ? error.message : '智能助手执行失败'
    state.value = 'error'
  } finally {
    running.value = false
    controller = null
  }
}

function stopAgent() {
  controller?.abort()
}

function resetRun() {
  steps.value = []
  answer.value = ''
  errorMessage.value = ''
  elapsedMs.value = 0
  toolCalls.value = 0
  stoppedReason.value = ''
  state.value = 'idle'
}

function formatArguments(arguments_: Record<string, unknown>): string {
  const entries = Object.entries(arguments_ || {})

  if (!entries.length) return '无参数'

  return entries
    .map(([key, value]) => {
      const text =
        typeof value === 'string' ? value : JSON.stringify(value)

      return `${key}=${text.length > 60 ? `${text.slice(0, 60)}…` : text}`
    })
    .join('，')
}

function formatDuration(value: number): string {
  if (!value) return '-'

  return value >= 1000
    ? `${(value / 1000).toFixed(2)} s`
    : `${value.toFixed(0)} ms`
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
    event.preventDefault()
    runAgent()
  }
}
</script>

<template>
  <div class="agent-page">
    <header class="agent-header">
      <div class="topbar-left">
        <span class="header-icon"><AppIcon name="bot" :size="20" /></span>
        <div>
          <h1>智能助手</h1>
          <p>
            多步骤调用知识库工具完成检索与回答，执行过程可追踪、可中止
          </p>
        </div>
      </div>

      <div class="header-meta">
        <span class="meta-item">
          状态：<strong>{{ statusText }}</strong>
        </span>
        <span v-if="elapsedMs" class="meta-item">
          耗时：{{ formatDuration(elapsedMs) }}
        </span>
        <span v-if="toolCalls" class="meta-item">
          工具调用：{{ toolCalls }} 次
        </span>
      </div>
    </header>

    <div class="agent-body">
      <section class="tool-panel">
        <div class="tool-panel-title">
          可用工具
          <span v-if="toolsLoading">加载中…</span>
        </div>

        <div class="tool-chips">
          <span
            v-for="tool in tools"
            :key="tool.name"
            class="tool-chip"
            :title="tool.description"
          >
            {{ tool.name }}
            <em v-if="tool.read_only">只读</em>
          </span>

          <span v-if="!toolsLoading && !tools.length" class="tool-empty">
            暂无可用工具
          </span>
        </div>

        <p class="tool-hint">
          所有工具均以当前登录用户身份执行，且仅支持只读查询；
          涉及修改或删除的操作不会由智能助手直接执行。
        </p>
      </section>

      <section class="run-panel">
        <div v-if="state === 'idle'" class="placeholder">
          <div class="placeholder-icon"><AppIcon name="bot" :size="30" /></div>
          <h2>描述你想了解的内容</h2>
          <p>助手会先规划步骤，再选择合适工具检索你的知识库。</p>

          <div class="example-list">
            <button
              v-for="example in examples"
              :key="example"
              class="example-item"
              type="button"
              @click="useExample(example)"
            >
              {{ example }}
            </button>
          </div>
        </div>

        <template v-else>
          <div class="status-line">
            <span
              class="status-dot"
              :class="{
                pending: running,
                success: state === 'done',
                failed: state === 'error',
              }"
            />

            <span>{{ statusText }}</span>

            <span v-if="stoppedReason === 'max_steps'" class="status-tag">
              达到最大步数
            </span>
            <span v-else-if="stoppedReason === 'timeout'" class="status-tag">
              执行超时
            </span>
          </div>

          <div v-if="steps.length" class="step-list">
            <div
              v-for="(step, index) in steps"
              :key="`${step.index}-${step.tool}-${index}`"
              class="step-card"
              :class="step.status"
            >
              <div class="step-head">
                <span class="step-index">#{{ index + 1 }}</span>
                <span class="step-tool">{{ step.tool }}</span>

                <span class="step-status">
                  {{
                    step.status === 'running'
                      ? '执行中'
                      : step.status === 'error'
                        ? '失败'
                        : '完成'
                  }}
                </span>

                <span class="step-duration">
                  {{ formatDuration(step.duration_ms) }}
                </span>
              </div>

              <div class="step-args">
                参数：{{ formatArguments(step.arguments) }}
              </div>

              <div class="step-summary" :class="{ error: step.status === 'error' }">
                {{ step.summary || '暂无结果' }}
              </div>
            </div>
          </div>

          <div v-if="errorMessage" class="error-box">
            {{ errorMessage }}
          </div>

          <div v-if="answer" class="answer-box">
            <div class="answer-label">最终回答</div>
            <div class="answer-content">{{ answer }}</div>
          </div>

          <div v-else-if="running && state !== 'tool'" class="answer-pending">
            正在生成回答…
          </div>

          <button
            v-if="state === 'aborted'"
            class="reset-button"
            type="button"
            @click="resetRun"
          >
            清空结果
          </button>
        </template>
      </section>
    </div>

    <footer class="composer">
      <textarea
        ref="composer"
        v-model="question"
        class="composer-input"
        rows="2"
        placeholder="例如：我的知识库里有哪些文档？总结一下关于部署的说明"
        :disabled="running"
        @keydown="handleKeydown"
      />

      <div class="composer-actions">
        <span class="composer-hint">Ctrl / ⌘ + Enter 发送</span>

        <button
          v-if="running"
          class="stop-button"
          type="button"
          @click="stopAgent"
        >
          中止
        </button>

        <button
          class="send-button"
          type="button"
          :disabled="!canSend"
          @click="runAgent"
        >
          {{ running ? '执行中…' : '开始执行' }}
        </button>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.agent-page {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  background: var(--color-slate-50);
}

.agent-header {
  flex-shrink: 0;
  min-height: 64px;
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

.agent-header h1{
  margin: 0 0 4px;
  font-size: 20px;
  color: var(--color-text-strong);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.agent-header p {
  margin: 0;
  color: var(--color-text-subtle);
  font-size: 12.5px;
}

.header-meta {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
  color: var(--color-text-muted);
  font-size: 12px;
}

.meta-item strong {
  color: var(--color-primary-700);
}

.agent-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 22px 32px 8px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.tool-panel {
  padding: 16px 18px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-bg);
  box-shadow: var(--shadow-sm);
}

.tool-panel-title {
  font-size: 13px;
  font-weight: 700;
  color: #334155;
  margin-bottom: 12px;
  display: flex;
  gap: 10px;
  align-items: center;
}

.tool-panel-title span {
  color: #94a3b8;
  font-size: 11px;
  font-weight: 400;
}

.tool-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.tool-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border-radius: 999px;
  background: #eff6ff;
  color: #1e3a8a;
  font-size: 12px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

.tool-chip em {
  font-family: inherit;
  font-style: normal;
  font-size: 10px;
  padding: 1px 5px;
  border-radius: 4px;
  background: #bfdbfe;
  color: #1e3a8a;
}

.tool-empty {
  color: #94a3b8;
  font-size: 12px;
}

.tool-hint {
  margin: 12px 0 0;
  color: #94a3b8;
  font-size: 11px;
  line-height: 1.7;
}

.run-panel {
  flex: 1;
  min-height: 240px;
  padding: 18px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-bg);
  box-shadow: var(--shadow-sm);
}

.placeholder {
  text-align: center;
  padding: 36px 12px;
}

.placeholder-icon {
  font-size: 32px;
}

.placeholder h2 {
  margin: 12px 0 8px;
  font-size: 16px;
  color: #0f172a;
}

.placeholder p {
  margin: 0 0 18px;
  color: #64748b;
  font-size: 13px;
}

.example-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: 520px;
  margin: 0 auto;
}

.example-item {
  padding: 10px 14px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-bg-subtle);
  color: var(--color-slate-700);
  font-size: 13px;
  text-align: left;
  transition:
    border-color var(--transition-fast),
    background var(--transition-fast),
    color var(--transition-fast),
    transform var(--transition-fast);
}

.example-item:hover {
  border-color: var(--color-primary-200);
  background: var(--color-primary-50);
  color: var(--color-primary-700);
  transform: translateX(3px);
}

.status-line {
  display: flex;
  align-items: center;
  gap: 10px;
  color: #475569;
  font-size: 13px;
  margin-bottom: 14px;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #d1d5db;
}

.status-dot.pending {
  background: #1e40af;
  animation: pulse 1.2s infinite;
}

.status-dot.success {
  background: #10b981;
}

.status-dot.failed {
  background: #dc2626;
}

@keyframes pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.35;
  }
}

.status-tag {
  padding: 2px 8px;
  border-radius: 999px;
  background: #fef3c7;
  color: #b45309;
  font-size: 11px;
}

.step-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 16px;
}

.step-card {
  border: 1px solid var(--color-border);
  border-left: 3px solid var(--color-primary-500);
  border-radius: var(--radius-md);
  padding: 10px 12px;
  background: var(--color-bg);
  box-shadow: var(--shadow-xs);
  transition: box-shadow var(--transition-fast);
}

.step-card:hover {
  box-shadow: var(--shadow-sm);
}

.step-card.error {
  border-left-color: var(--color-danger-600);
  background: var(--color-danger-50);
}

.step-head {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 12px;
}

.step-index {
  color: #94a3b8;
}

.step-tool {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  color: #1e3a8a;
  font-weight: 600;
}

.step-status {
  padding: 1px 7px;
  border-radius: 999px;
  background: #dbeafe;
  color: #1e3a8a;
  font-size: 11px;
}

.step-card.error .step-status {
  background: #fee2e2;
  color: #b91c1c;
}

.step-duration {
  margin-left: auto;
  color: #94a3b8;
}

.step-args {
  margin-top: 8px;
  color: #64748b;
  font-size: 11px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  overflow-wrap: anywhere;
}

.step-summary {
  margin-top: 6px;
  color: #334155;
  font-size: 12px;
  line-height: 1.7;
}

.step-summary.error {
  color: #b91c1c;
}

.error-box {
  padding: 12px 14px;
  border: 1px solid var(--color-danger-100);
  border-radius: var(--radius-md);
  background: var(--color-danger-50);
  color: var(--color-danger-700);
  font-size: 13px;
}

.answer-box {
  margin-top: 8px;
  padding: 16px;
  border: 1px solid var(--color-primary-100);
  border-radius: var(--radius-lg);
  background: var(--color-primary-50);
}

.answer-label {
  color: var(--color-primary-700);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 1px;
  margin-bottom: 10px;
}

.answer-content {
  color: var(--color-slate-800);
  font-size: 14px;
  line-height: 1.9;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.answer-pending {
  color: #94a3b8;
  font-size: 13px;
}

.reset-button {
  margin-top: 14px;
  padding: 8px 14px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #fff;
  color: #475569;
  font-size: 12px;
  cursor: pointer;
}

.composer {
  flex-shrink: 0;
  padding: 14px 32px 20px;
  background: rgba(255, 255, 255, 0.94);
  border-top: 1px solid var(--color-border);
}

.composer-input {
  width: 100%;
  padding: 12px 14px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-md);
  background: var(--color-bg);
  color: var(--color-slate-800);
  font-size: 14px;
  line-height: 1.6;
  resize: none;
  box-sizing: border-box;
  font-family: inherit;
  transition:
    border-color var(--transition-fast),
    box-shadow var(--transition-fast);
}

.composer-input:focus {
  outline: none;
  border-color: var(--color-primary-500);
  box-shadow:
    0 0 0 2px var(--color-slate-50),
    0 0 0 4px var(--color-focus);
}

.composer-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 10px;
}

.composer-hint {
  color: #94a3b8;
  font-size: 11px;
  margin-right: auto;
}

.stop-button {
  padding: 9px 16px;
  border: 1px solid #fca5a5;
  border-radius: var(--radius-md);
  background: var(--color-bg);
  color: var(--color-danger-700);
  font-size: 13px;
  font-weight: 600;
  transition:
    background var(--transition-fast),
    border-color var(--transition-fast);
}

.stop-button:hover {
  background: var(--color-danger-50);
  border-color: var(--color-danger-600);
}

.send-button {
  padding: 9px 22px;
  border: 0;
  border-radius: var(--radius-md);
  background: var(--color-primary);
  color: #fff;
  font-size: 13px;
  font-weight: 600;
  box-shadow: var(--shadow-primary-sm);
  transition:
    transform var(--transition-fast),
    filter var(--transition-fast),
    box-shadow var(--transition-fast);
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
  opacity: 0.55;
  box-shadow: none;
  cursor: not-allowed;
}

@media (max-width: 760px) {
  .agent-header {
    flex-direction: column;
    align-items: flex-start;
    padding: 18px;
  }

  .agent-body {
    padding: 16px;
  }

  .composer {
    padding: 12px 16px 16px;
  }
}
</style>

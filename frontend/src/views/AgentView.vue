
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
import {
  activeRun,
  activeRunId,
  clearFinishedAgentRuns,
  deleteAgentRun,
  draftQuestion,
  ensureAgentUserScope,
  isActiveRunRunning,
  isAgentRunning,
  loadAgentTools,
  runningRunId,
  runs,
  selectAgentRun,
  setAgentViewActive,
  startAgentRun,
  stopAgentRun,
  tools,
  toolsLoading,
} from '../stores/agentStore'
import type { AgentRunRecord, AgentRunState } from '../stores/agentStore'

defineOptions({ name: 'AgentView' })

const composer = ref<HTMLTextAreaElement | null>(null)
const bodyContainer = ref<HTMLElement | null>(null)

const examples = [
  '我的知识库里有哪些文档？',
  '总结一下知识库中关于配置的说明',
  '默认端口是多少？给出出处',
]

const state = computed<AgentRunState>(() => activeRun.value?.state ?? 'idle')
const steps = computed(() => activeRun.value?.steps ?? [])
const answer = computed(() => activeRun.value?.answer ?? '')
const errorMessage = computed(() => activeRun.value?.errorMessage ?? '')
const elapsedMs = computed(() => activeRun.value?.elapsedMs ?? 0)
const toolCalls = computed(() => activeRun.value?.toolCalls ?? 0)
const stoppedReason = computed(() => activeRun.value?.stoppedReason ?? '')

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
  () => draftQuestion.value.trim().length > 0 && !isAgentRunning.value,
)

const hasFinishedRuns = computed(() =>
  runs.value.some((item) => item.id !== runningRunId.value),
)

function scrollToBottom() {
  nextTick(() => {
    if (bodyContainer.value) {
      bodyContainer.value.scrollTop = bodyContainer.value.scrollHeight
    }
  })
}

watch(
  () => [
    activeRun.value?.steps.length,
    activeRun.value?.answer.length,
    activeRun.value?.state,
  ],
  () => {
    if (isActiveRunRunning.value) {
      scrollToBottom()
    }
  },
)

onMounted(() => {
  ensureAgentUserScope()
  setAgentViewActive(true)
  loadAgentTools()
})

onActivated(() => {
  ensureAgentUserScope()
  setAgentViewActive(true)
  loadAgentTools()
})

onDeactivated(() => {
  setAgentViewActive(false)
})

onUnmounted(() => {
  setAgentViewActive(false)
})

function useExample(text: string) {
  draftQuestion.value = text
  composer.value?.focus()
}

function runAgent() {
  if (!canSend.value) return
  void startAgentRun()
}

function rerunActive() {
  if (!activeRun.value || isAgentRunning.value) return
  void startAgentRun(activeRun.value.question)
}

function startNewQuestion() {
  selectAgentRun(null)
  nextTick(() => {
    composer.value?.focus()
  })
}

function runChipLabel(item: AgentRunRecord): string {
  const cleaned = item.question.replace(/\s+/g, ' ').trim()
  return cleaned.length > 18 ? `${cleaned.slice(0, 18)}…` : cleaned
}

function stepStatusLabel(status: string): string {
  if (status === 'running') return '执行中'
  if (status === 'error') return '失败'
  if (status === 'aborted') return '已中止'
  return '完成'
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

    <div ref="bodyContainer" class="agent-body">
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
        <div v-if="runs.length" class="history-bar">
          <div class="history-label">最近任务</div>

          <div class="history-list">
            <div
              v-for="item in runs"
              :key="item.id"
              class="history-chip"
              :class="{ active: activeRunId === item.id }"
              :title="item.question"
              @click="selectAgentRun(item.id)"
            >
              <span
                class="status-dot small"
                :class="{
                  pending: item.id === runningRunId,
                  success: item.state === 'done',
                  failed: item.state === 'error',
                  aborted: item.state === 'aborted',
                }"
              />
              <span class="history-chip-text">{{ runChipLabel(item) }}</span>
              <button
                v-if="item.id !== runningRunId"
                type="button"
                class="history-chip-close"
                aria-label="删除此记录"
                @click.stop="deleteAgentRun(item.id)"
              >
                <AppIcon name="close" :size="12" />
              </button>
            </div>
          </div>

          <div class="history-actions">
            <button
              v-if="activeRun"
              type="button"
              class="history-action-btn"
              @click="startNewQuestion"
            >
              <AppIcon name="plus" :size="13" />
              新提问
            </button>
            <button
              v-if="hasFinishedRuns"
              type="button"
              class="history-action-btn subtle"
              @click="clearFinishedAgentRuns"
            >
              清空记录
            </button>
          </div>
        </div>

        <div v-if="!activeRun || state === 'idle'" class="placeholder">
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
          <div class="question-banner">
            <span class="question-tag">提问</span>
            <div class="question-text">{{ activeRun.question }}</div>
          </div>

          <div class="status-line">
            <span
              class="status-dot"
              :class="{
                pending: isActiveRunRunning,
                success: state === 'done',
                failed: state === 'error',
                aborted: state === 'aborted',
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
                  {{ stepStatusLabel(step.status) }}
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

          <div v-else-if="isActiveRunRunning && state !== 'tool'" class="answer-pending">
            正在生成回答…
          </div>

          <div
            v-if="state === 'done' || state === 'error' || state === 'aborted'"
            class="run-footer-actions"
          >
            <button
              v-if="state === 'error' || state === 'aborted'"
              class="reset-button"
              type="button"
              :disabled="isAgentRunning"
              @click="rerunActive"
            >
              重新执行
            </button>
            <button
              class="reset-button"
              type="button"
              @click="startNewQuestion"
            >
              新建提问
            </button>
          </div>
        </template>
      </section>
    </div>

    <footer class="composer">
      <textarea
        ref="composer"
        v-model="draftQuestion"
        class="composer-input"
        rows="2"
        placeholder="例如：我的知识库里有哪些文档？总结一下关于部署的说明"
        :disabled="isAgentRunning"
        @keydown="handleKeydown"
      />

      <div class="composer-actions">
        <span class="composer-hint">Ctrl / ⌘ + Enter 发送</span>

        <button
          v-if="isAgentRunning"
          class="stop-button"
          type="button"
          @click="stopAgentRun"
        >
          中止
        </button>

        <button
          class="send-button"
          type="button"
          :disabled="!canSend"
          @click="runAgent"
        >
          {{ isAgentRunning ? '执行中…' : '开始执行' }}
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
  gap: 18px;
  background: transparent;
}

.agent-header {
  flex-shrink: 0;
  min-height: 74px;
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

.agent-header h1 {
  margin: 0 0 3px;
  font-size: 22px;
  color: var(--color-amber-strong);
  font-weight: 800;
  letter-spacing: -0.01em;
}

.agent-header p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13.5px;
  font-weight: 600;
}

.header-meta {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 13px;
  font-weight: 700;
}

.meta-item {
  padding: 6px 14px;
  border-radius: var(--radius-full);
  background: var(--color-lavender-light);
  color: var(--color-lavender-ink);
  box-shadow: var(--clay-shadow-badge);
}

.meta-item strong {
  color: var(--color-text-strong);
}

.agent-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  margin: -10px -14px;
  padding: 14px 14px 24px;
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.tool-panel {
  flex-shrink: 0;
  padding: 24px 28px;
  border: 0;
  border-radius: var(--radius-cards);
  background: var(--clay-card-lavender-bg);
  box-shadow: var(--clay-shadow-card);
}

.tool-panel-title {
  font-size: 15px;
  font-weight: 800;
  color: var(--color-lavender-ink);
  margin-bottom: 14px;
  display: flex;
  gap: 10px;
  align-items: center;
}

.tool-panel-title span {
  color: var(--color-text-subtle);
  font-size: 12px;
  font-weight: 600;
}

.tool-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}

.tool-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 7px 15px;
  border-radius: var(--radius-full);
  background: var(--color-sky);
  color: var(--color-sky-ink);
  font-size: 13px;
  font-weight: 700;
  font-family: var(--font-mono);
  box-shadow: var(--clay-shadow-badge);
}

.tool-chip em {
  font-family: var(--font-sans);
  font-style: normal;
  font-size: 11px;
  font-weight: 800;
  padding: 2px 8px;
  border-radius: var(--radius-full);
  background: var(--color-mint);
  color: var(--color-mint-ink);
  box-shadow: var(--clay-shadow-badge);
}

.tool-empty {
  color: var(--color-text-subtle);
  font-size: 13px;
  font-weight: 600;
}

.tool-hint {
  margin: 14px 0 0;
  color: var(--color-lavender-ink);
  opacity: 0.78;
  font-size: 12.5px;
  font-weight: 600;
  line-height: 1.7;
}

.run-panel {
  flex: 1 0 auto;
  min-height: 260px;
  padding: 28px 32px;
  border: 0;
  border-radius: var(--radius-cards);
  background: var(--clay-card-bg);
  box-shadow: var(--clay-shadow-card);
}

.placeholder {
  text-align: center;
  padding: 28px 16px;
  max-width: 600px;
  margin: 0 auto;
}

.placeholder-icon {
  width: 72px;
  height: 72px;
  margin: 0 auto 18px;
  display: grid;
  place-items: center;
  border-radius: 26px;
  background: var(--clay-btn-lavender-bg);
  color: #ffffff;
  box-shadow:
    6px 6px 14px rgba(196, 181, 253, 0.5),
    -4px -4px 10px rgba(255, 255, 255, 0.85),
    inset 3px 3px 6px rgba(255, 255, 255, 0.5),
    inset -3px -3px 6px rgba(81, 53, 138, 0.2);
  transform: rotate(-2deg);
}

.placeholder h2 {
  margin: 0 0 10px;
  font-size: 24px;
  font-weight: 800;
  color: var(--color-amber-strong);
}

.placeholder p {
  margin: 0 0 24px;
  color: var(--color-text-muted);
  font-size: 15px;
  font-weight: 600;
}

.example-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
  max-width: 540px;
  margin: 0 auto;
}

.example-item {
  padding: 15px 20px;
  border: 0;
  border-radius: var(--radius-buttons);
  background: var(--clay-card-white-bg);
  color: var(--color-text-strong);
  font-size: 14.5px;
  font-weight: 700;
  text-align: left;
  box-shadow: var(--clay-shadow-soft);
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring),
    background 260ms ease;
}

.example-item:hover {
  background: var(--clay-card-pink-bg);
  color: var(--color-text-strong);
  box-shadow: var(--clay-shadow-soft-hover);
  transform: translateY(-3px);
}

.example-item:active {
  transform: scaleX(1.04) scaleY(0.92) translateY(4px);
  box-shadow: var(--clay-shadow-soft-pressed);
}

.status-line {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 8px 18px;
  border-radius: var(--radius-full);
  background: var(--clay-card-white-bg);
  color: var(--color-text-strong);
  font-size: 14px;
  font-weight: 700;
  margin-bottom: 20px;
  box-shadow: var(--clay-shadow-soft);
}

.status-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--color-lavender);
}

.status-dot.pending {
  background: var(--color-clay-pink-deep);
  animation: pulse 1.2s infinite;
}

.status-dot.success {
  background: #10b981;
}

.status-dot.failed {
  background: var(--color-peach-deep);
}

.status-dot.aborted {
  background: var(--color-text-subtle);
}

.status-dot.small {
  width: 8px;
  height: 8px;
  flex-shrink: 0;
}

.history-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding-bottom: 18px;
  margin-bottom: 20px;
  border-bottom: 1px dashed rgba(124, 63, 88, 0.14);
}

.history-label {
  font-size: 12.5px;
  font-weight: 800;
  color: var(--color-text-muted);
  flex-shrink: 0;
}

.history-list {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  flex: 1;
  min-width: 0;
}

.history-chip {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  max-width: 240px;
  padding: 6px 12px;
  border-radius: var(--radius-full);
  background: var(--clay-card-white-bg);
  color: var(--color-text);
  font-size: 12.5px;
  font-weight: 700;
  cursor: pointer;
  box-shadow: var(--clay-shadow-badge);
  transition:
    transform 240ms var(--clay-spring),
    background 220ms ease,
    box-shadow 220ms ease;
}

.history-chip:hover {
  transform: translateY(-1px);
  background: var(--clay-card-pink-bg);
}

.history-chip.active {
  background: var(--clay-btn-lavender-bg);
  color: #ffffff;
  box-shadow: var(--clay-shadow-soft);
}

.history-chip-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.history-chip-close {
  display: inline-grid;
  place-items: center;
  width: 18px;
  height: 18px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: rgba(124, 63, 88, 0.1);
  color: currentColor;
  flex-shrink: 0;
}

.history-chip.active .history-chip-close {
  background: rgba(255, 255, 255, 0.24);
}

.history-chip-close:hover {
  background: rgba(124, 63, 88, 0.22);
}

.history-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
}

.history-action-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 12px;
  border: 0;
  border-radius: var(--radius-full);
  background: var(--clay-btn-cream-bg);
  color: var(--color-text-strong);
  font-size: 12px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

.history-action-btn.subtle {
  background: transparent;
  color: var(--color-text-muted);
  box-shadow: none;
}

.history-action-btn.subtle:hover {
  color: var(--color-peach-ink);
}

.question-banner {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 18px;
  padding: 14px 18px;
  border-radius: 22px;
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
}

.question-tag {
  flex-shrink: 0;
  padding: 3px 10px;
  border-radius: var(--radius-full);
  background: var(--color-lavender-light);
  color: var(--color-lavender-ink);
  font-size: 12px;
  font-weight: 800;
}

.question-text {
  color: var(--color-text-strong);
  font-size: 15px;
  font-weight: 700;
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.run-footer-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
}

.run-footer-actions .reset-button {
  margin-top: 0;
}

.reset-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.step-card.aborted .step-status {
  background: var(--color-cream);
  color: var(--color-text-muted);
}

@keyframes pulse {
  0%,
  100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.45;
    transform: scale(0.85);
  }
}

.status-tag {
  padding: 4px 12px;
  border-radius: var(--radius-full);
  background: var(--color-lemon);
  color: var(--color-lemon-ink);
  font-size: 12px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

.step-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin-bottom: 22px;
}

.step-card {
  border: 0;
  border-radius: 24px;
  padding: 18px 22px;
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring);
}

.step-card:hover {
  transform: translateY(-2px);
  box-shadow: var(--clay-shadow-soft-hover);
}

.step-card.error {
  background: var(--clay-card-peach-bg);
}

.step-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  font-size: 13.5px;
}

.step-index {
  display: inline-grid;
  place-items: center;
  padding: 3px 10px;
  border-radius: var(--radius-full);
  background: var(--color-cream);
  color: var(--color-amber-strong);
  font-weight: 800;
  font-size: 12px;
  box-shadow: var(--clay-shadow-badge);
}

.step-tool {
  font-family: var(--font-mono);
  color: var(--color-lavender-ink);
  font-weight: 700;
}

.step-status {
  padding: 4px 12px;
  border-radius: var(--radius-full);
  background: var(--color-mint);
  color: var(--color-mint-ink);
  font-size: 12px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

.step-card.running .step-status {
  background: var(--color-lemon);
  color: var(--color-lemon-ink);
}

.step-card.error .step-status {
  background: var(--color-peach);
  color: var(--color-peach-ink);
}

.step-duration {
  margin-left: auto;
  color: var(--color-text-subtle);
  font-size: 12px;
  font-weight: 700;
}

.step-args {
  margin-top: 10px;
  padding: 8px 12px;
  border-radius: 14px;
  background: var(--clay-input-bg);
  box-shadow: var(--clay-shadow-input);
  color: var(--color-text-muted);
  font-size: 12px;
  font-family: var(--font-mono);
  overflow-wrap: anywhere;
}

.step-summary {
  margin-top: 10px;
  color: var(--color-text-strong);
  font-size: 14px;
  line-height: 1.7;
}

.step-summary.error {
  color: var(--color-peach-ink);
  font-weight: 700;
}

.error-box {
  padding: 16px 20px;
  border: 0;
  border-radius: 22px;
  background: var(--clay-card-peach-bg);
  color: var(--color-peach-ink);
  font-size: 14px;
  font-weight: 700;
  box-shadow: var(--clay-shadow-badge);
}

.answer-box {
  margin-top: 12px;
  padding: 24px 26px;
  border: 0;
  border-radius: 28px;
  background: var(--clay-card-mint-bg);
  box-shadow: var(--clay-shadow-soft);
}

.answer-label {
  display: inline-block;
  padding: 5px 14px;
  border-radius: var(--radius-full);
  background: var(--color-mint);
  color: var(--color-mint-ink);
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.06em;
  margin-bottom: 14px;
  box-shadow: var(--clay-shadow-badge);
}

.answer-content {
  color: var(--color-text-strong);
  font-size: 15px;
  line-height: 1.9;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.answer-pending {
  color: var(--color-lavender-ink);
  font-size: 14px;
  font-weight: 700;
}

.reset-button {
  margin-top: 16px;
  padding: 10px 20px;
  background: var(--clay-btn-cream-bg);
  color: var(--color-text-strong);
  font-size: 14px;
  box-shadow: var(--clay-shadow-soft);
}

.composer {
  flex-shrink: 0;
  padding: 18px 24px 20px;
  border-radius: var(--radius-cards);
  background: var(--clay-card-bg);
  box-shadow: var(--clay-shadow-card);
}

.composer-input {
  width: 100%;
  padding: 16px 20px;
  border: 0;
  border-radius: var(--radius-inputs);
  background: var(--clay-input-bg);
  color: var(--color-text-strong);
  font-size: 15px;
  font-weight: 600;
  line-height: 1.6;
  resize: none;
  box-sizing: border-box;
  font-family: inherit;
  box-shadow: var(--clay-shadow-input);
  transition:
    box-shadow 300ms var(--clay-spring),
    background 260ms ease;
}

.composer-input::placeholder {
  color: var(--color-text-subtle);
  font-weight: 400;
}

.composer-input:focus {
  outline: none;
  background: #ffffff;
  box-shadow: var(--clay-shadow-input-focus);
}

.composer-actions {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-top: 14px;
}

.composer-hint {
  color: var(--color-text-subtle);
  font-size: 12.5px;
  font-weight: 700;
  margin-right: auto;
}

.stop-button {
  padding: 12px 22px;
  background: var(--clay-btn-danger-bg);
  color: #ffffff;
  font-size: 14px;
  text-shadow: 0 1px 2px rgba(155, 34, 66, 0.22);
  box-shadow: var(--clay-shadow-danger);
}

.send-button {
  padding: 12px 28px;
  font-size: 15px;
  font-weight: 800;
}

.send-button:disabled {
  opacity: 0.5;
  box-shadow: var(--clay-shadow-badge);
  cursor: not-allowed;
}

@media (max-width: 900px) {
  .agent-body {
    margin: -8px -8px;
    padding: 12px 8px 20px;
  }
}

@media (max-width: 760px) {
  .agent-header {
    flex-direction: column;
    align-items: flex-start;
    padding: 16px 18px;
    border-radius: 24px;
  }

  .tool-panel,
  .run-panel,
  .composer {
    padding: 18px;
    border-radius: 24px;
  }
}
</style>

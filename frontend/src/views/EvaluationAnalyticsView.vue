<template>
  <div class="analytics-layout">
    <main class="main-area">
      <header class="topbar">
        <div class="topbar-left">
          <span class="header-icon"><AppIcon name="chart-line" :size="20" /></span>
          <div>
            <h1>实验分析与指标对比</h1>
            <p class="header-desc">
              对比不同参数配置下的评估结果，观察 Reranker 对检索指标的影响，辅助选择更合适的检索配置
            </p>
          </div>
        </div>

        <button
          class="secondary-button"
          :disabled="loading"
          @click="loadRuns(true)"
        >
          ↻ 刷新数据
        </button>
      </header>

      <div class="page-content">
        <div class="intro-banner">
          <div class="intro-icon"><AppIcon name="chart-line" :size="22" /></div>
          <div>
            <h3>追踪 RAG 系统的检索质量变化</h3>
            <p>
              对比不同参数配置下的评估结果，观察 Reranker
              对检索指标的影响，辅助选择更合适的检索配置。
            </p>
          </div>
        </div>

        <!-- 数据集选择 -->
        <section class="panel">
          <div class="panel-header">
            <div>
              <h2>分析范围</h2>
              <p>选择需要分析的评估数据集。</p>
            </div>
          </div>

          <div class="dataset-selector">
            <div class="form-field">
              <label>评估数据集</label>
              <select
                v-model="selectedDatasetId"
                @change="onDatasetChange"
              >
                <option value="">请选择数据集</option>
                <option
                  v-for="dataset in datasets"
                  :key="dataset.id"
                  :value="dataset.id"
                >
                  {{ dataset.name }}
                </option>
              </select>
            </div>

            <div class="dataset-summary" v-if="selectedDataset">
              <div>
                <span class="summary-label">测试问题</span>
                <strong>{{ selectedDataset.question_count }}</strong>
              </div>

              <div>
                <span class="summary-label">评估运行次数</span>
                <strong>{{ runs.length }}</strong>
              </div>

              <div>
                <span class="summary-label">最近评估</span>
                <strong>{{ latestRun ? formatDate(latestRun.created_at) : '-' }}</strong>
              </div>
            </div>
          </div>
        </section>

        <div v-if="loading" class="loading-state">
          正在加载评估数据...
        </div>

        <template v-else-if="selectedDataset">
          <div v-if="runs.length === 0" class="empty-state">
            <div class="empty-icon"><AppIcon name="chart-bar" :size="26" /></div>
            <h3>当前数据集还没有评估记录</h3>
            <p>请先前往 RAG 评估页面完成一次评估。</p>
            <router-link to="/evaluation" class="primary-link">
              前往评估管理
            </router-link>
          </div>

          <template v-else>
            <!-- 历史概况 -->
            <div class="stats-grid">
              <div class="stat-card">
                <div class="stat-label">总评估次数</div>
                <div class="stat-value">{{ runs.length }}</div>
                <div class="stat-desc">当前数据集的历史运行记录</div>
              </div>

              <div class="stat-card">
                <div class="stat-label">最新评估状态</div>
                <div class="stat-value status-value">
                  {{ statusText(latestRun?.status) }}
                </div>
                <div class="stat-desc">
                  {{ latestRun ? formatDate(latestRun.created_at) : '-' }}
                </div>
              </div>

              <div class="stat-card">
                <div class="stat-label">最新测试问题数</div>
                <div class="stat-value">
                  {{ latestRun?.question_count ?? 0 }}
                </div>
                <div class="stat-desc">参与最新一次评估的问题</div>
              </div>

              <div class="stat-card">
                <div class="stat-label">历史最佳实验</div>
                <div class="stat-value best-value">
                  {{ bestRun ? shortId(bestRun.id) : '-' }}
                </div>
                <div class="stat-desc">
                  按当前选择指标的重排后得分
                </div>
              </div>
            </div>

            <!-- 实验选择 -->
            <section class="panel">
              <div class="panel-header">
                <div>
                  <div class="section-eyebrow">EXPERIMENT COMPARISON</div>
                  <h2>选择实验进行对比</h2>
                  <p>选择两次评估运行，比较其参数和指标表现。</p>
                </div>
              </div>

              <div class="compare-selectors">
                <div class="compare-card">
                  <div class="compare-label">
                    <span class="dot dot-a"></span>
                    实验 A
                  </div>

                  <select v-model="runAId" @change="onCompareChange">
                    <option
                      v-for="run in runs"
                      :key="run.id"
                      :value="run.id"
                    >
                      {{ shortId(run.id) }} · {{ formatDate(run.created_at) }}
                    </option>
                  </select>

                  <div v-if="runA" class="compare-parameters">
                    <span>Top K: {{ runA.parameters?.top_k ?? '-' }}</span>
                    <span>阈值: {{ runA.parameters?.min_similarity ?? '-' }}</span>
                    <span>Rerank: {{ runA.parameters?.rerank_top_n ?? '-' }}</span>
                    <span>Metric K: {{ runA.parameters?.metric_k ?? '-' }}</span>
                  </div>
                </div>

                <div class="compare-card">
                  <div class="compare-label">
                    <span class="dot dot-b"></span>
                    实验 B
                  </div>

                  <select v-model="runBId" @change="onCompareChange">
                    <option
                      v-for="run in runs"
                      :key="run.id"
                      :value="run.id"
                    >
                      {{ shortId(run.id) }} · {{ formatDate(run.created_at) }}
                    </option>
                  </select>

                  <div v-if="runB" class="compare-parameters">
                    <span>Top K: {{ runB.parameters?.top_k ?? '-' }}</span>
                    <span>阈值: {{ runB.parameters?.min_similarity ?? '-' }}</span>
                    <span>Rerank: {{ runB.parameters?.rerank_top_n ?? '-' }}</span>
                    <span>Metric K: {{ runB.parameters?.metric_k ?? '-' }}</span>
                  </div>
                </div>
              </div>

              <div v-if="runAId === runBId" class="same-run-hint">
                当前选择的是同一次实验。请选择不同运行记录以比较实验差异。
              </div>
            </section>

            <!-- 单次实验内部重排前后对比 -->
            <section class="panel">
              <div class="panel-header">
                <div>
                  <div class="section-eyebrow">RERANKER IMPACT</div>
                  <h2>实验 A：Reranker 效果分析</h2>
                  <p>比较实验 A 中重排前和重排后的指标变化。</p>
                </div>
              </div>

              <div class="form-field metric-selector">
                <label>重点观察指标</label>
                <select v-model="selectedMetric">
                  <option
                    v-for="metric in metricNames"
                    :key="metric"
                    :value="metric"
                  >
                    {{ metricLabel(metric) }}
                  </option>
                </select>
              </div>

              <div v-if="runA" class="impact-summary">
                <div class="impact-card">
                  <span class="impact-label">重排前</span>
                  <strong>{{ formatMetric(metricValue(runA, 'retrieval', selectedMetric)) }}</strong>
                </div>

                <div class="impact-arrow">→</div>

                <div class="impact-card after">
                  <span class="impact-label">重排后</span>
                  <strong>{{ formatMetric(metricValue(runA, 'reranked', selectedMetric)) }}</strong>
                </div>

                <div
                  class="impact-delta"
                  :class="deltaClass(runA, selectedMetric)"
                >
                  <span>变化幅度</span>
                  <strong>
                    {{ signedMetricDelta(runA, selectedMetric) }}
                  </strong>
                  <small>
                    {{ deltaDescription(runA, selectedMetric) }}
                  </small>
                </div>
              </div>

              <div v-if="runA" class="bar-comparison">
                <div class="bar-legend">
                  <span><i class="legend-before"></i>重排前</span>
                  <span><i class="legend-after"></i>重排后</span>
                </div>

                <div
                  v-for="bar in impactBars"
                  :key="bar.label"
                  class="bar-group"
                >
                  <div class="bar-heading">
                    <span>{{ bar.label }}</span>
                    <strong>{{ formatMetric(bar.value) }}</strong>
                  </div>

                  <div class="bar-track">
                    <div
                      class="bar-fill"
                      :class="bar.type"
                      :style="{ width: `${bar.width}%` }"
                    ></div>
                  </div>
                </div>
              </div>

              <div v-else class="empty-state compact">
                暂无实验 A 数据。
              </div>
            </section>

            <!-- 两次实验对比 -->
            <section class="panel">
              <div class="panel-header">
                <div>
                  <div class="section-eyebrow">RUN TO RUN COMPARISON</div>
                  <h2>实验 A 与实验 B 指标对比</h2>
                  <p>查看两次实验重排前后各项指标的差异。</p>
                </div>
              </div>

              <div v-if="runA && runB && runA.id !== runB.id">
                <div class="comparison-chart">
                  <div class="chart-legend">
                    <span><i class="legend-a"></i>实验 A</span>
                    <span><i class="legend-b"></i>实验 B</span>
                  </div>

                  <div
                    v-for="metric in metricNames"
                    :key="metric"
                    class="comparison-metric"
                  >
                    <div class="comparison-metric-title">
                      {{ metricLabel(metric) }}
                    </div>

                    <div class="comparison-bars">
                      <div class="comparison-bar-row">
                        <span>A</span>
                        <div class="comparison-track">
                          <div
                            class="comparison-fill fill-a"
                            :style="{
                              width: comparisonWidth(
                                metricValue(runA, 'reranked', metric),
                                metricValue(runA, 'reranked', metric),
                                metricValue(runB, 'reranked', metric),
                              ) + '%'
                            }"
                          ></div>
                        </div>
                        <strong>
                          {{ formatMetric(metricValue(runA, 'reranked', metric)) }}
                        </strong>
                      </div>

                      <div class="comparison-bar-row">
                        <span>B</span>
                        <div class="comparison-track">
                          <div
                            class="comparison-fill fill-b"
                            :style="{
                              width: comparisonWidth(
                                metricValue(runB, 'reranked', metric),
                                metricValue(runA, 'reranked', metric),
                                metricValue(runB, 'reranked', metric),
                              ) + '%'
                            }"
                          ></div>
                        </div>
                        <strong>
                          {{ formatMetric(metricValue(runB, 'reranked', metric)) }}
                        </strong>
                      </div>
                    </div>
                  </div>
                </div>

                <div class="metric-table-wrapper">
                  <table class="metric-table">
                    <thead>
                      <tr>
                        <th>指标</th>
                        <th>实验 A 重排前</th>
                        <th>实验 A 重排后</th>
                        <th>实验 B 重排前</th>
                        <th>实验 B 重排后</th>
                        <th>B - A</th>
                      </tr>
                    </thead>

                    <tbody>
                      <tr
                        v-for="metric in metricNames"
                        :key="metric"
                      >
                        <td class="metric-name">
                          {{ metricLabel(metric) }}
                        </td>
                        <td>{{ formatMetric(metricValue(runA, 'retrieval', metric)) }}</td>
                        <td>{{ formatMetric(metricValue(runA, 'reranked', metric)) }}</td>
                        <td>{{ formatMetric(metricValue(runB, 'retrieval', metric)) }}</td>
                        <td>{{ formatMetric(metricValue(runB, 'reranked', metric)) }}</td>
                        <td
                          :class="comparisonDeltaClass(metric)"
                        >
                          {{ comparisonDelta(metric) }}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>

              <div v-else class="empty-state compact">
                请选择两次不同的实验记录进行对比。
              </div>
            </section>

            <!-- 历史趋势 -->
            <section class="panel">
              <div class="panel-header">
                <div>
                  <div class="section-eyebrow">EXPERIMENT HISTORY</div>
                  <h2>历史指标趋势</h2>
                  <p>观察当前数据集多次评估的重排后指标变化。</p>
                </div>
              </div>

              <div class="form-field trend-selector">
                <label>趋势指标</label>
                <select v-model="trendMetric">
                  <option
                    v-for="metric in metricNames"
                    :key="metric"
                    :value="metric"
                  >
                    {{ metricLabel(metric) }}
                  </option>
                </select>
              </div>

              <div v-if="trendPoints.length" class="trend-list">
                <div
                  v-for="(point, index) in trendPoints"
                  :key="point.id"
                  class="trend-row"
                >
                  <div class="trend-index">
                    {{ trendPoints.length - index }}
                  </div>

                  <div class="trend-info">
                    <strong>{{ shortId(point.id) }}</strong>
                    <span>{{ formatDate(point.created_at) }}</span>
                  </div>

                  <div class="trend-parameters">
                    Top K {{ point.parameters?.top_k ?? '-' }}
                    · Rerank {{ point.parameters?.rerank_top_n ?? '-' }}
                  </div>

                  <div class="trend-value">
                    {{ formatMetric(point.value) }}
                  </div>

                  <div class="trend-bar-track">
                    <div
                      class="trend-bar"
                      :style="{ width: trendWidth(point.value) + '%' }"
                    ></div>
                  </div>
                </div>
              </div>

              <div v-else class="empty-state compact">
                当前没有可展示的趋势数据。
              </div>
            </section>

            <!-- 历史记录 -->
            <section class="panel">
              <div class="panel-header">
                <div>
                  <div class="section-eyebrow">RUN HISTORY</div>
                  <h2>全部实验记录</h2>
                  <p>按时间查看当前数据集的评估运行记录。</p>
                </div>
              </div>

              <div class="history-table-wrapper">
                <table class="history-table">
                  <thead>
                    <tr>
                      <th>运行 ID</th>
                      <th>运行时间</th>
                      <th>问题数</th>
                      <th>Top K</th>
                      <th>Similarity</th>
                      <th>Rerank Top N</th>
                      <th>Metric K</th>
                      <th>状态</th>
                      <th>操作</th>
                    </tr>
                  </thead>

                  <tbody>
                    <tr
                      v-for="run in runs"
                      :key="run.id"
                    >
                      <td>{{ shortId(run.id) }}</td>
                      <td>{{ formatDate(run.created_at) }}</td>
                      <td>{{ run.question_count }}</td>
                      <td>{{ run.parameters?.top_k ?? '-' }}</td>
                      <td>{{ run.parameters?.min_similarity ?? '-' }}</td>
                      <td>{{ run.parameters?.rerank_top_n ?? '-' }}</td>
                      <td>{{ run.parameters?.metric_k ?? '-' }}</td>
                      <td>
                        <span
                          class="status-pill"
                          :class="
                            run.status === 'completed'
                              ? 'status-complete'
                              : run.status === 'failed'
                                ? 'status-failed'
                                : 'status-pending'
                          "
                        >
                          {{ statusText(run.status) }}
                        </span>
                      </td>
                      <td>
                        <button
                          class="text-button"
                          @click="viewRunDetail(run)"
                        >
                          查看详情
                        </button>

                        <button
                          class="text-button"
                          @click="selectForComparison(run)"
                        >
                          设为实验 A
                        </button>

                        <button
                          class="text-button"
                          @click="selectForComparisonB(run)"
                        >
                          设为实验 B
                        </button>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>
          </template>
        </template>

        <div v-else class="empty-state">
          <div class="empty-icon"><AppIcon name="folder" :size="26" /></div>
          <h3>请选择评估数据集</h3>
          <p>选择数据集后，即可查看实验历史和指标对比。</p>
          <router-link to="/evaluation" class="primary-link">
            前往评估管理
          </router-link>
        </div>
      </div>
    </main>

    <div v-if="toast.message" class="toast" :class="toast.type">
      {{ toast.message }}
    </div>
  </div>
</template>

<script setup lang="ts">
import AppIcon from '../components/AppIcon.vue'
import {
  computed,
  onActivated,
  onBeforeUnmount,
  onMounted,
  ref,
} from 'vue'
import { useRouter } from 'vue-router'

defineOptions({ name: 'EvaluationAnalyticsView' })

import {
  getEvaluationDatasets,
  getEvaluationRuns,
} from '../api/evaluation'

import type {
  EvaluationDataset,
  EvaluationRun,
} from '../api/evaluation'

const router = useRouter()

const datasets = ref<EvaluationDataset[]>([])
const runs = ref<EvaluationRun[]>([])

const selectedDatasetId = ref('')
const runAId = ref('')
const runBId = ref('')

const selectedMetric = ref('')
const trendMetric = ref('')

const loading = ref(false)

const toast = ref({
  message: '',
  type: 'success',
})

let toastTimer: ReturnType<typeof setTimeout> | null = null

function notify(message: string, type = 'success') {
  toast.value = { message, type }

  if (toastTimer) {
    clearTimeout(toastTimer)
  }

  toastTimer = setTimeout(() => {
    toast.value.message = ''
  }, 3000)
}

const selectedDataset = computed(() => {
  return datasets.value.find(
    dataset => dataset.id === selectedDatasetId.value,
  ) || null
})

const latestRun = computed(() => {
  return runs.value[0] || null
})

const runA = computed(() => {
  return runs.value.find(run => run.id === runAId.value) || null
})

const runB = computed(() => {
  return runs.value.find(run => run.id === runBId.value) || null
})

// 只从后端真实返回的 summary 中提取指标名称。
const metricNames = computed(() => {
  const names = new Set<string>()

  for (const run of runs.value) {
    const retrieval = run.summary?.retrieval || {}
    const reranked = run.summary?.reranked || {}

    Object.keys(retrieval).forEach(name => names.add(name))
    Object.keys(reranked).forEach(name => names.add(name))
  }

  return Array.from(names).sort()
})

const bestRun = computed(() => {
  if (!runs.value.length || !selectedMetric.value) {
    return null
  }

  const completedRuns = runs.value.filter(
    run => run.status === 'completed',
  )

  if (!completedRuns.length) return null

  return completedRuns.reduce((best, current) => {
    const bestValue = metricValue(
      best,
      'reranked',
      selectedMetric.value,
    )

    const currentValue = metricValue(
      current,
      'reranked',
      selectedMetric.value,
    )

    return currentValue > bestValue ? current : best
  })
})

const impactBars = computed(() => {
  if (!runA.value || !selectedMetric.value) return []

  return [
    {
      label: '重排前',
      type: 'before',
      value: metricValue(runA.value, 'retrieval', selectedMetric.value),
    },
    {
      label: '重排后',
      type: 'after',
      value: metricValue(runA.value, 'reranked', selectedMetric.value),
    },
  ].map(item => ({
    ...item,
    width: normalizedWidth(item.value, [
      metricValue(runA.value!, 'retrieval', selectedMetric.value),
      metricValue(runA.value!, 'reranked', selectedMetric.value),
    ]),
  }))
})

const trendPoints = computed(() => {
  if (!trendMetric.value) return []

  return [...runs.value]
    .filter(run => run.status === 'completed')
    .reverse()
    .map(run => ({
      id: run.id,
      created_at: run.created_at,
      parameters: run.parameters,
      value: metricValue(run, 'reranked', trendMetric.value),
    }))
})

const maxTrendValue = computed(() => {
  return Math.max(
    0,
    ...trendPoints.value.map(point => Math.abs(point.value)),
  )
})

async function loadDatasets() {
  try {
    const response = await getEvaluationDatasets({
      limit: 100,
      offset: 0,
    }) as unknown as EvaluationDataset[]

    datasets.value = Array.isArray(response) ? response : []

    if (
      !selectedDatasetId.value &&
      datasets.value.length
    ) {
      selectedDatasetId.value = datasets.value[0].id
      await loadRuns()
    }
  } catch (error) {
    notify(getErrorMessage(error), 'error')
  }
}

async function loadRuns(preserveSelection = false) {
  if (!selectedDatasetId.value) {
    runs.value = []
    return
  }

  loading.value = true

  try {
    const response = await getEvaluationRuns(
      selectedDatasetId.value,
    ) as unknown as EvaluationRun[]

    runs.value = Array.isArray(response) ? response : []

    const validRunIds = new Set(runs.value.map(run => run.id))

    // 接口按创建时间倒序返回，前两条作为默认比较对象；切回刷新时保留已有选择。
    if (!preserveSelection || !validRunIds.has(runAId.value)) {
      runAId.value = runs.value[0]?.id || ''
    }

    if (!preserveSelection || !validRunIds.has(runBId.value)) {
      runBId.value = runs.value[1]?.id || runs.value[0]?.id || ''
    }

    const names = new Set<string>()

    for (const run of runs.value) {
      Object.keys(run.summary?.retrieval || {}).forEach(
        name => names.add(name),
      )
      Object.keys(run.summary?.reranked || {}).forEach(
        name => names.add(name),
      )
    }

    const sortedNames = Array.from(names).sort()
    const firstMetric = sortedNames[0] || ''

    if (!preserveSelection || !names.has(selectedMetric.value)) {
      selectedMetric.value = firstMetric
    }

    if (!preserveSelection || !names.has(trendMetric.value)) {
      trendMetric.value = firstMetric
    }
  } catch (error) {
    runs.value = []
    notify(getErrorMessage(error), 'error')
  } finally {
    loading.value = false
  }
}

async function onDatasetChange() {
  runAId.value = ''
  runBId.value = ''
  runs.value = []
  selectedMetric.value = ''
  trendMetric.value = ''

  await loadRuns()
}

function onCompareChange() {
  // 比较数据由 computed 自动更新。
}

// 查看单次评估运行的逐题详情。
function viewRunDetail(run: EvaluationRun) {
  router.push({
    name: 'evaluation-run-detail',
    params: {
      runId: run.id,
    },
  })
}

function metricValue(
  run: EvaluationRun | null,
  phase: 'retrieval' | 'reranked',
  metric: string,
) {
  if (!run || !metric) return 0

  const value = run.summary?.[phase]?.[metric]

  const numberValue = Number(value)

  return Number.isFinite(numberValue) ? numberValue : 0
}

function normalizedWidth(value: number, values: number[]) {
  const max = Math.max(0, ...values.map(item => Math.abs(item)))

  if (max === 0) return 0

  return Math.max(0, Math.min(100, Math.abs(value) / max * 100))
}

function comparisonWidth(
  value: number,
  valueA: number,
  valueB: number,
) {
  return normalizedWidth(value, [valueA, valueB])
}

function trendWidth(value: number) {
  if (maxTrendValue.value === 0) return 0

  return Math.max(
    0,
    Math.min(100, Math.abs(value) / maxTrendValue.value * 100),
  )
}

function delta(run: EvaluationRun, metric: string) {
  return (
    metricValue(run, 'reranked', metric) -
    metricValue(run, 'retrieval', metric)
  )
}

function signedMetricDelta(run: EvaluationRun, metric: string) {
  const value = delta(run, metric)
  return `${value > 0 ? '+' : ''}${formatMetric(value)}`
}

function deltaClass(run: EvaluationRun, metric: string) {
  const value = delta(run, metric)

  if (value > 0) return 'delta-positive'
  if (value < 0) return 'delta-negative'

  return 'delta-neutral'
}

function deltaDescription(run: EvaluationRun, metric: string) {
  const value = delta(run, metric)

  if (value > 0) return '重排后指标上升'
  if (value < 0) return '重排后指标下降'

  return '重排前后没有变化'
}

function comparisonDelta(metric: string) {
  if (!runA.value || !runB.value) return '-'

  const value =
    metricValue(runB.value, 'reranked', metric) -
    metricValue(runA.value, 'reranked', metric)

  return `${value > 0 ? '+' : ''}${formatMetric(value)}`
}

function comparisonDeltaClass(metric: string) {
  if (!runA.value || !runB.value) return ''

  const value =
    metricValue(runB.value, 'reranked', metric) -
    metricValue(runA.value, 'reranked', metric)

  if (value > 0) return 'positive'
  if (value < 0) return 'negative'

  return ''
}

function metricLabel(name: string) {
  const labels: Record<string, string> = {
    precision: '准确率',
    precision_at_k: 'Precision@K',
    recall: '召回率',
    recall_at_k: 'Recall@K',
    f1: 'F1 分数',
    f1_score: 'F1 分数',
    mrr: 'MRR',
    ndcg: 'NDCG',
    ndcg_at_k: 'NDCG@K',
    map: 'MAP',
    map_at_k: 'MAP@K',
    hit_rate: '命中率',
    hit_rate_at_k: 'Hit Rate@K',
  }

  return labels[name.toLowerCase()] || name
}

function formatMetric(value: number | null | undefined) {
  if (
    value === null ||
    value === undefined ||
    !Number.isFinite(Number(value))
  ) {
    return '-'
  }

  return Number(value).toFixed(4)
}

function formatDate(value: string) {
  if (!value) return '-'

  return new Date(value).toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function shortId(id: string) {
  return id ? id.slice(0, 8) : '-'
}

function statusText(status?: string) {
  if (status === 'completed') return '已完成'
  if (status === 'running') return '执行中'
  if (status === 'failed') return '失败'

  return status || '-'
}

function selectForComparison(run: EvaluationRun) {
  runAId.value = run.id
  notify(`已将 ${shortId(run.id)} 设置为实验 A。`)
}

function selectForComparisonB(run: EvaluationRun) {
  runBId.value = run.id
  notify(`已将 ${shortId(run.id)} 设置为实验 B。`)
}

function getErrorMessage(error: unknown) {
  if (error instanceof Error) {
    return error.message
  }

  return '加载失败，请稍后重试。'
}

let skipNextActivated = false

onMounted(async () => {
  skipNextActivated = true
  await loadDatasets()
})

onActivated(async () => {
  if (skipNextActivated) {
    skipNextActivated = false
    return
  }

  // 切回实验分析时静默同步新数据集与最新评估运行，同时保留当前对比选项
  await loadDatasets()
  if (selectedDatasetId.value) {
    const exists = datasets.value.some(
      dataset => dataset.id === selectedDatasetId.value,
    )
    if (exists) {
      await loadRuns(true)
    } else {
      selectedDatasetId.value = datasets.value[0]?.id || ''
      await loadRuns(false)
    }
  }
})

onBeforeUnmount(() => {
  if (toastTimer) {
    clearTimeout(toastTimer)
    toastTimer = null
  }
})
</script>

<style scoped>
* {
  box-sizing: border-box;
}

.analytics-layout {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 100%;
  background: transparent;
  color: var(--color-text);
  font-family: var(--font-sans);
}

/* Main */
.main-area {
  flex: 1;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.topbar {
  min-height: 74px;
  flex-shrink: 0;
  padding: 14px 26px;
  border-radius: var(--radius-cards);
  background: var(--clay-card-bg);
  box-shadow: var(--clay-shadow-card);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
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

.topbar h1 {
  font-size: 22px;
  margin: 0 0 3px;
  font-weight: 800;
  letter-spacing: -0.01em;
  color: var(--color-amber-strong);
}

.header-desc {
  margin: 0;
  font-size: 13.5px;
  font-weight: 600;
  color: var(--color-text-muted);
}

.page-content {
  flex: 1;
  overflow-y: auto;
  max-width: 1200px;
  width: 100%;
  margin: 0 auto;
  padding: 6px 12px 48px;
  box-sizing: border-box;
}

/* Buttons */
.primary-button,
.secondary-button {
  border-radius: var(--radius-buttons);
  padding: 12px 22px;
  font-size: 14px;
  font-weight: 800;
  cursor: pointer;
  white-space: nowrap;
}

.secondary-button {
  color: var(--color-text-strong);
  background: var(--clay-btn-cream-bg);
  box-shadow: var(--clay-shadow-soft);
}

.secondary-button:hover:not(:disabled) {
  background: var(--clay-card-lavender-bg);
  color: var(--color-lavender-ink);
  box-shadow: var(--clay-shadow-soft-hover);
}

.secondary-button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

/* Links */
.primary-link {
  display: inline-block;
  padding: 13px 26px;
  color: #ffffff;
  background: var(--clay-btn-pink-bg);
  border-radius: var(--radius-buttons);
  font-size: 15px;
  font-weight: 800;
  text-shadow: 0 1px 2px rgba(124, 63, 88, 0.24);
  box-shadow: var(--clay-shadow-pink);
  text-decoration: none;
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring);
}

.primary-link:hover {
  transform: translateY(-4px);
  box-shadow: var(--clay-shadow-pink-hover);
}

.primary-link:active {
  transform: scaleX(1.05) scaleY(0.9) translateY(6px);
  box-shadow: var(--clay-shadow-pink-pressed);
}

/* Banner */
.intro-banner {
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 24px 28px;
  border-radius: var(--radius-cards);
  background: var(--clay-card-lavender-bg);
  border: 0;
  box-shadow: var(--clay-shadow-card);
  margin-bottom: 28px;
}

.intro-banner h3 {
  margin: 0 0 6px;
  font-size: 18px;
  font-weight: 800;
  color: var(--color-lavender-ink);
}

.intro-banner p {
  margin: 0;
  color: var(--color-lavender-ink);
  opacity: 0.82;
  font-size: 14px;
  font-weight: 600;
  line-height: 1.7;
}

/* Panel */
.panel {
  background: var(--clay-card-bg);
  border: 0;
  border-radius: var(--radius-cards);
  padding: 28px 32px;
  margin-bottom: 28px;
  box-shadow: var(--clay-shadow-card);
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 18px;
  margin-bottom: 24px;
}

.panel-header h2 {
  font-size: 22px;
  font-weight: 800;
  color: var(--color-amber-strong);
  margin: 0 0 6px;
}

.panel-header p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13.5px;
  font-weight: 600;
}

.section-eyebrow {
  display: inline-block;
  padding: 4px 12px;
  border-radius: var(--radius-full);
  background: var(--color-clay-pink-light);
  color: var(--color-text-strong);
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.08em;
  margin-bottom: 10px;
  box-shadow: var(--clay-shadow-badge);
}

/* Dataset */
.dataset-selector {
  display: flex;
  align-items: flex-end;
  gap: 32px;
}

.form-field {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
}

.form-field label {
  color: var(--color-text-strong);
  font-size: 13px;
  font-weight: 700;
  padding-left: 4px;
}

.form-field select {
  width: 100%;
  min-width: 0;
  padding: 13px 16px;
  border: 0;
  border-radius: var(--radius-inputs);
  background: var(--clay-input-bg);
  color: var(--color-text-strong);
  font-size: 14px;
  font-weight: 700;
  outline: none;
  box-shadow: var(--clay-shadow-input);
  transition:
    box-shadow 300ms var(--clay-spring),
    background 260ms ease;
}

.form-field select:focus {
  background: #ffffff;
  box-shadow: var(--clay-shadow-input-focus);
}

.dataset-selector > .form-field {
  width: 340px;
  max-width: 100%;
}

.dataset-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
}

.dataset-summary > div {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: 12px 18px;
  border-radius: 20px;
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
}

.summary-label {
  color: var(--color-text-subtle);
  font-size: 12px;
  font-weight: 700;
}

.dataset-summary strong {
  font-size: 16px;
  font-weight: 800;
  color: var(--color-amber-strong);
}

/* Stats */
.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 24px;
  margin-bottom: 28px;
}

.stat-card {
  background: var(--clay-card-bg);
  padding: 24px;
  border: 0;
  border-radius: var(--radius-cards);
  box-shadow: var(--clay-shadow-card);
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring);
}

.stat-card:nth-child(1) {
  background: var(--clay-card-pink-bg);
}

.stat-card:nth-child(2) {
  background: var(--clay-card-mint-bg);
}

.stat-card:nth-child(3) {
  background: var(--clay-card-sky-bg);
}

.stat-card:nth-child(4) {
  background: var(--clay-card-lavender-bg);
}

.stat-card:hover {
  transform: translateY(-4px);
  box-shadow: var(--clay-shadow-card-hover);
}

.stat-label {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-text-strong);
  opacity: 0.8;
}

.stat-value {
  font-size: 30px;
  font-weight: 800;
  color: var(--color-amber-strong);
  margin-top: 10px;
  line-height: 1.15;
}

.stat-value.status-value {
  font-size: 22px;
}

.best-value {
  color: var(--color-lavender-ink);
  font-size: 22px;
  font-family: var(--font-mono);
}

.stat-desc {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-muted);
  margin-top: 6px;
}

.metric-selector,
.trend-selector {
  width: 240px;
  max-width: 100%;
  margin-bottom: 22px;
}

/* Compare */
.compare-selectors {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 24px;
}

.compare-card {
  padding: 22px 24px;
  border: 0;
  border-radius: 26px;
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
}

.compare-label {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 15px;
  font-weight: 800;
  color: var(--color-amber-strong);
  margin-bottom: 14px;
}

.dot {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  box-shadow: var(--clay-shadow-badge);
}

.dot-a {
  background: var(--color-clay-pink-deep);
}

.dot-b {
  background: var(--color-lavender);
}

.compare-card select {
  width: 100%;
  padding: 12px 16px;
  border: 0;
  border-radius: var(--radius-inputs);
  background: var(--clay-input-bg);
  color: var(--color-text-strong);
  font-size: 13.5px;
  font-weight: 700;
  box-shadow: var(--clay-shadow-input);
  outline: none;
}

.compare-card select:focus {
  background: #ffffff;
  box-shadow: var(--clay-shadow-input-focus);
}

.compare-parameters {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 16px;
}

.compare-parameters span {
  padding: 6px 12px;
  background: var(--color-sky-light);
  color: var(--color-sky-ink);
  border-radius: var(--radius-full);
  font-size: 12px;
  font-weight: 700;
  box-shadow: var(--clay-shadow-badge);
}

.same-run-hint {
  margin-top: 16px;
  padding: 12px 18px;
  border-radius: 20px;
  background: var(--clay-card-lemon-bg);
  color: var(--color-lemon-ink);
  font-size: 13px;
  font-weight: 700;
  box-shadow: var(--clay-shadow-badge);
}

/* Impact */
.impact-summary {
  display: grid;
  grid-template-columns: 1fr 48px 1fr 1fr;
  gap: 16px;
  align-items: center;
}

.impact-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 20px 22px;
  border: 0;
  border-radius: 24px;
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
}

.impact-card.after {
  background: var(--clay-card-mint-bg);
}

.impact-label {
  color: var(--color-text-muted);
  font-size: 12.5px;
  font-weight: 700;
}

.impact-card strong {
  font-size: 28px;
  font-weight: 800;
  color: var(--color-amber-strong);
}

.impact-arrow {
  color: var(--color-clay-pink-deep);
  text-align: center;
  font-size: 26px;
  font-weight: 800;
}

.impact-delta {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 20px 22px;
  border-radius: 24px;
  background: var(--clay-card-lavender-bg);
  box-shadow: var(--clay-shadow-soft);
}

.impact-delta span,
.impact-delta small {
  color: var(--color-lavender-ink);
  opacity: 0.82;
  font-size: 12px;
  font-weight: 700;
}

.impact-delta strong {
  font-size: 26px;
  font-weight: 800;
}

.delta-positive strong {
  color: var(--color-mint-ink);
}

.delta-negative strong {
  color: var(--color-peach-ink);
}

.delta-neutral strong {
  color: var(--color-text-muted);
}

/* Bars */
.bar-comparison {
  margin-top: 26px;
  padding: 22px 24px;
  background: var(--clay-card-white-bg);
  border: 0;
  border-radius: 26px;
  box-shadow: var(--clay-shadow-soft);
}

.bar-legend,
.chart-legend {
  display: flex;
  gap: 20px;
  margin-bottom: 18px;
}

.bar-legend span,
.chart-legend span {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--color-text-strong);
  font-size: 13px;
  font-weight: 700;
}

.legend-before,
.legend-after,
.legend-a,
.legend-b {
  display: inline-block;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  box-shadow: var(--clay-shadow-badge);
}

.legend-before {
  background: var(--color-lavender);
}

.legend-after {
  background: var(--color-clay-pink-deep);
}

.legend-a {
  background: var(--color-clay-pink-deep);
}

.legend-b {
  background: var(--color-lavender);
}

.bar-group {
  margin-top: 16px;
}

.bar-heading {
  display: flex;
  justify-content: space-between;
  margin-bottom: 8px;
  font-size: 13px;
  font-weight: 700;
  color: var(--color-text-strong);
}

.bar-track,
.comparison-track,
.trend-bar-track {
  height: 16px;
  border-radius: var(--radius-full);
  background: var(--clay-input-bg);
  box-shadow: var(--clay-shadow-input);
  overflow: hidden;
  padding: 2px;
}

.bar-fill {
  height: 100%;
  border-radius: var(--radius-full);
  box-shadow: var(--clay-shadow-badge);
  transition: width 360ms var(--clay-spring);
}

.bar-fill.before {
  background: var(--clay-btn-lavender-bg);
}

.bar-fill.after {
  background: var(--clay-btn-pink-bg);
}

/* Comparison chart */
.comparison-chart {
  padding: 22px 24px;
  background: var(--clay-card-white-bg);
  border: 0;
  border-radius: 26px;
  box-shadow: var(--clay-shadow-soft);
  margin-bottom: 24px;
}

.comparison-metric {
  padding: 16px 0;
  border-top: 2px dashed rgba(124, 63, 88, 0.1);
}

.comparison-metric-title {
  margin-bottom: 12px;
  font-size: 14px;
  font-weight: 800;
  color: var(--color-amber-strong);
}

.comparison-bar-row {
  display: grid;
  grid-template-columns: 24px 1fr 72px;
  gap: 12px;
  align-items: center;
  margin-top: 10px;
  font-size: 13px;
  font-weight: 700;
}

.comparison-bar-row > span {
  color: var(--color-text-muted);
}

.comparison-bar-row strong {
  text-align: right;
  color: var(--color-text-strong);
}

.comparison-fill {
  height: 100%;
  border-radius: var(--radius-full);
  box-shadow: var(--clay-shadow-badge);
  transition: width 360ms var(--clay-spring);
}

.fill-a {
  background: var(--clay-btn-pink-bg);
}

.fill-b {
  background: var(--clay-btn-lavender-bg);
}

/* Tables */
.metric-table-wrapper,
.history-table-wrapper {
  overflow-x: auto;
  border-radius: 22px;
  padding: 8px;
  background: rgba(255, 255, 255, 0.72);
  box-shadow: var(--clay-shadow-input);
}

.metric-table,
.history-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0 8px;
  font-size: 13.5px;
}

.metric-table th,
.metric-table td,
.history-table th,
.history-table td {
  padding: 13px 14px;
  text-align: left;
  white-space: nowrap;
}

.metric-table th,
.history-table th {
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.05em;
}

.metric-table tbody tr,
.history-table tbody tr {
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
}

.metric-table tbody td:first-child,
.history-table tbody td:first-child {
  border-radius: 16px 0 0 16px;
}

.metric-table tbody td:last-child,
.history-table tbody td:last-child {
  border-radius: 0 16px 16px 0;
}

.metric-name {
  font-weight: 800;
  color: var(--color-text-strong);
}

.positive {
  color: var(--color-mint-ink);
  font-weight: 800;
}

.negative {
  color: var(--color-peach-ink);
  font-weight: 800;
}

.text-button {
  margin-right: 6px;
  padding: 6px 12px;
  border: 0;
  border-radius: var(--radius-full);
  background: var(--clay-card-sky-bg);
  color: var(--color-sky-ink);
  font-size: 12px;
  font-weight: 800;
  cursor: pointer;
  white-space: nowrap;
  box-shadow: var(--clay-shadow-badge);
}

.text-button:hover {
  background: var(--clay-card-pink-bg);
  color: var(--color-text-strong);
  transform: translateY(-2px);
}

/* Trend */
.trend-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.trend-row {
  display: grid;
  grid-template-columns: 36px 165px 1fr 84px minmax(110px, 240px);
  align-items: center;
  gap: 16px;
  padding: 14px 18px;
  border: 0;
  border-radius: 22px;
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
}

.trend-index {
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  border-radius: 12px;
  background: var(--color-lemon);
  color: var(--color-lemon-ink);
  font-size: 12px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

.trend-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.trend-info strong {
  font-size: 13px;
  font-weight: 800;
  color: var(--color-text-strong);
  font-family: var(--font-mono);
}

.trend-info span,
.trend-parameters {
  color: var(--color-text-subtle);
  font-size: 12px;
  font-weight: 600;
}

.trend-value {
  font-size: 14px;
  font-weight: 800;
  color: var(--color-amber-strong);
  text-align: right;
}

.trend-bar-track {
  height: 12px;
}

.trend-bar {
  height: 100%;
  border-radius: var(--radius-full);
  background: var(--clay-btn-mint-bg);
  box-shadow: var(--clay-shadow-badge);
}

/* Status */
.status-pill {
  display: inline-block;
  padding: 5px 12px;
  border-radius: var(--radius-full);
  font-size: 12px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

.status-complete {
  background: var(--color-mint);
  color: var(--color-mint-ink);
}

.status-pending {
  background: var(--color-lemon);
  color: var(--color-lemon-ink);
}

.status-failed {
  background: var(--color-peach);
  color: var(--color-peach-ink);
}

/* Empty/loading */
.loading-state,
.empty-state {
  text-align: center;
  padding: 46px 20px;
  color: var(--color-text-muted);
  font-size: 14.5px;
  font-weight: 700;
}

.empty-state h3 {
  color: var(--color-amber-strong);
  font-size: 19px;
  margin: 12px 0 8px;
}

.empty-state p {
  font-size: 13.5px;
  margin: 0 0 20px;
}

.empty-state.compact {
  padding: 28px 20px;
}

/* Toast */
.toast {
  position: fixed;
  right: 28px;
  bottom: 28px;
  z-index: 200;
  padding: 15px 24px;
  border-radius: var(--radius-buttons);
  background: var(--clay-btn-mint-bg);
  color: var(--color-mint-ink);
  font-size: 14px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-modal);
  animation: clay-pop 300ms var(--clay-spring);
}

.toast.error {
  background: var(--clay-btn-danger-bg);
  color: #ffffff;
}

/* Responsive */
@media (max-width: 1150px) {
  .stats-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
  }

  .impact-summary {
    grid-template-columns: 1fr 40px 1fr;
  }

  .impact-delta {
    grid-column: 1 / -1;
  }
}

@media (max-width: 760px) {
  .topbar {
    flex-wrap: wrap;
    padding: 14px 18px;
    border-radius: 24px;
  }

  .topbar h1 {
    font-size: 18px;
  }

  .page-content {
    padding: 6px 4px 36px;
  }

  .panel {
    padding: 20px;
    border-radius: 26px;
  }

  .stat-card {
    padding: 18px;
  }

  .stat-value {
    font-size: 24px;
  }

  .dataset-selector {
    align-items: stretch;
    flex-direction: column;
    gap: 18px;
  }

  .dataset-selector > .form-field {
    width: 100%;
  }

  .compare-selectors {
    grid-template-columns: 1fr;
  }

  .impact-summary {
    grid-template-columns: 1fr 28px 1fr;
  }

  .impact-card {
    padding: 14px;
  }

  .impact-card strong {
    font-size: 22px;
  }

  .trend-row {
    grid-template-columns: 32px 1fr 72px;
    gap: 10px;
  }

  .trend-parameters {
    display: none;
  }

  .trend-bar-track {
    grid-column: 2 / -1;
  }

  .intro-banner {
    align-items: flex-start;
    padding: 18px;
    border-radius: 24px;
  }
}
</style>
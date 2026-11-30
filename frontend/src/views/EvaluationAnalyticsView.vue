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
          @click="loadRuns"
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
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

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

async function loadRuns() {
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

    // 接口按创建时间倒序返回，前两条作为默认比较对象。
    runAId.value = runs.value[0]?.id || ''
    runBId.value = runs.value[1]?.id || runs.value[0]?.id || ''

    const names = new Set<string>()

    for (const run of runs.value) {
      Object.keys(run.summary?.retrieval || {}).forEach(
        name => names.add(name),
      )
      Object.keys(run.summary?.reranked || {}).forEach(
        name => names.add(name),
      )
    }

    const firstMetric = Array.from(names).sort()[0] || ''

    selectedMetric.value = firstMetric
    trendMetric.value = firstMetric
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

onMounted(async () => {
  await loadDatasets()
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
  background: var(--color-slate-50);
  color: var(--color-slate-800);
  font-family: var(--font-sans);
}

/* Sidebar */

.sidebar {
  width: 250px;
  min-width: 250px;
  background: #111827;
  color: #fff;
  display: flex;
  flex-direction: column;
  padding: 24px 16px 16px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 0 9px;
  font-size: 18px;
  font-weight: 700;
  margin-bottom: 48px;
}

.brand-icon {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  border-radius: 10px;
  background: #1e40af;
  font-size: 19px;
}

.nav-section {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.nav-label {
  padding: 0 12px;
  margin-bottom: 10px;
  color: #64748b;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 1px;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px;
  border-radius: 8px;
  text-decoration: none;
  color: #d1d5db;
  font-size: 14px;
  transition: 0.2s;
}

.nav-item:hover {
  background: #1f2937;
  color: #fff;
}

.nav-item.active {
  background: #172554;
  color: #fff;
}

.sidebar-bottom {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: auto;
  padding: 16px 4px 4px;
  border-top: 1px solid #293548;
}

.user-avatar {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  background: #1e40af;
  border-radius: 50%;
  font-size: 14px;
}

.user-info {
  flex: 1;
  min-width: 0;
}

.user-name {
  font-size: 13px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
}

.user-role {
  margin-top: 3px;
  color: #94a3b8;
  font-size: 11px;
}

.logout-button {
  border: 0;
  background: transparent;
  color: #94a3b8;
  font-size: 20px;
  cursor: pointer;
}

/* Main */

.main-area {
  flex: 1;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.topbar {
  min-height: 64px;
  padding: 0 32px;
  background: var(--color-bg);
  border-bottom: 1px solid var(--color-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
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

.topbar h1{
  font-size: 20px;
  margin: 0 0 3px;
  font-weight: 600;
  letter-spacing: -0.01em;
  color: var(--color-text-strong);
}

/* 功能说明副标题（替代原面包屑） */
.header-desc {
  margin: 0;
  font-size: 14px;
  color: var(--color-text-subtle);
}

.page-content {
  flex: 1;
  overflow-y: auto;
  max-width: 1450px;
  width: 100%;
  margin: 0 auto;
  padding: 30px 38px 60px;
  box-sizing: border-box;
}

/* Buttons */

.primary-button,
.secondary-button {
  border-radius: 7px;
  padding: 10px 16px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: 0.2s;
  white-space: nowrap;
}

.primary-button {
  color: #fff;
  background: var(--color-primary);
  border: 1px solid transparent;
  box-shadow: var(--shadow-primary-sm);
}

.primary-button:hover {
  filter: brightness(1.07);
  box-shadow: var(--shadow-primary);
}

.secondary-button {
  color: var(--color-slate-600);
  background: var(--color-bg);
  border: 1px solid var(--color-border-strong);
}

.secondary-button:hover {
  background: var(--color-slate-100);
}

/* Links */

.primary-link {
  display: inline-block;
  padding: 10px 16px;
  color: #fff;
  background: var(--color-primary);
  border-radius: var(--radius-md);
  font-size: 12px;
  font-weight: 600;
  box-shadow: var(--shadow-primary-sm);
  text-decoration: none;
  transition:
    transform var(--transition-fast),
    filter var(--transition-fast);
}

.primary-link:hover {
  filter: brightness(1.07);
  transform: translateY(-1px);
}

/* Banner */

.intro-banner {
  display: flex;
  align-items: center;
  gap: 17px;
  padding: 21px 24px;
  border-radius: var(--radius-lg);
  background: var(--color-primary-50);
  border: 1px solid var(--color-primary-100);
  margin-bottom: 24px;
}

.intro-icon {
  width: 48px;
  height: 48px;
  display: grid;
  place-items: center;
  border-radius: var(--radius-md);
  background: var(--color-bg);
  box-shadow: var(--shadow-sm);
  font-size: 23px;
  flex-shrink: 0;
}

.intro-banner h3 {
  margin: 0 0 6px;
  font-size: 15px;
}

.intro-banner p {
  margin: 0;
  color: #64748b;
  font-size: 13px;
  line-height: 1.7;
}

/* Panel */

.panel {
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: 24px;
  margin-bottom: 22px;
  box-shadow: var(--shadow-sm);
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 18px;
  margin-bottom: 22px;
}

.panel-header h2 {
  font-size: 17px;
  margin: 0 0 7px;
}

.panel-header p {
  margin: 0;
  color: #94a3b8;
  font-size: 12px;
}

.section-eyebrow {
  color: #1e40af;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 1.2px;
  margin-bottom: 7px;
}

/* Dataset */

.dataset-selector {
  display: flex;
  align-items: flex-end;
  gap: 30px;
}

.form-field {
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-width: 0;
}

.form-field label {
  color: #475569;
  font-size: 12px;
  font-weight: 600;
}

.form-field select {
  width: 100%;
  min-width: 0;
  padding: 10px 11px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  background: var(--color-bg);
  color: var(--color-slate-800);
  font-size: 12px;
  outline: none;
  transition:
    border-color var(--transition-fast),
    box-shadow var(--transition-fast);
}

.form-field select:focus {
  border-color: var(--color-primary-500);
  box-shadow:
    0 0 0 2px var(--color-slate-50),
    0 0 0 4px var(--color-focus);
}

.dataset-selector > .form-field {
  width: 330px;
  max-width: 100%;
}

.dataset-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 30px;
}

.dataset-summary > div {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.summary-label {
  color: #94a3b8;
  font-size: 11px;
}

.dataset-summary strong {
  font-size: 14px;
}

/* Stats */

.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 24px;
}

.stat-card {
  background: var(--color-bg);
  padding: 20px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  transition:
    transform var(--transition-fast),
    box-shadow var(--transition-fast);
}

.stat-card:hover {
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}

.stat-label {
  font-size: 12px;
  color: var(--color-text-muted);
}

.stat-value {
  font-size: 25px;
  font-weight: 700;
  color: var(--color-text-strong);
  margin-top: 10px;
}

.stat-value.status-value {
  font-size: 20px;
}

.best-value {
  color: #1e40af;
  font-size: 21px;
}

.stat-desc {
  font-size: 11px;
  color: #94a3b8;
  margin-top: 5px;
}

/* Form */

.metric-selector,
.trend-selector {
  width: 220px;
  max-width: 100%;
  margin-bottom: 20px;
}

/* Compare */

.compare-selectors {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 18px;
}

.compare-card {
  padding: 18px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-bg);
  box-shadow: var(--shadow-xs);
}

.compare-label {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 700;
  margin-bottom: 12px;
}

.dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
}

.dot-a {
  background: #1e40af;
}

.dot-b {
  background: #64748b;
}

.compare-card select {
  width: 100%;
  padding: 10px;
  border: 1px solid #dbe1ea;
  border-radius: 6px;
  background: #fff;
  font-size: 12px;
}

.compare-parameters {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 14px;
}

.compare-parameters span {
  padding: 6px 8px;
  background: #eff6ff;
  color: #475569;
  border-radius: 5px;
  font-size: 10px;
}

.same-run-hint {
  color: #b45309;
  font-size: 11px;
  margin-top: 13px;
}

/* Impact */

.impact-summary {
  display: grid;
  grid-template-columns: 1fr 45px 1fr 1fr;
  gap: 12px;
  align-items: center;
}

.impact-card {
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding: 18px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #f8fafc;
}

.impact-card.after {
  background: #eff6ff;
  border-color: #dbeafe;
}

.impact-label {
  color: #64748b;
  font-size: 11px;
}

.impact-card strong {
  font-size: 25px;
}

.impact-arrow {
  color: #94a3b8;
  text-align: center;
  font-size: 23px;
}

.impact-delta {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 15px;
  border-radius: 8px;
  background: #f8fafc;
}

.impact-delta span,
.impact-delta small {
  color: #64748b;
  font-size: 11px;
}

.impact-delta strong {
  font-size: 22px;
}

.delta-positive strong {
  color: #10b981;
}

.delta-negative strong {
  color: #dc2626;
}

.delta-neutral strong {
  color: #64748b;
}

/* Bars */

.bar-comparison {
  margin-top: 26px;
  padding: 18px;
  background: #fbfcff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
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
  gap: 7px;
  color: #64748b;
  font-size: 11px;
}

.legend-before,
.legend-after,
.legend-a,
.legend-b {
  display: inline-block;
  width: 9px;
  height: 9px;
  border-radius: 3px;
}

.legend-before {
  background: #94a3b8;
}

.legend-after {
  background: #1e40af;
}

.legend-a {
  background: #1e40af;
}

.legend-b {
  background: #64748b;
}

.bar-group {
  margin-top: 15px;
}

.bar-heading {
  display: flex;
  justify-content: space-between;
  margin-bottom: 7px;
  font-size: 11px;
}

.bar-track,
.comparison-track,
.trend-bar-track {
  height: 11px;
  border-radius: 999px;
  background: #e5e7eb;
  overflow: hidden;
}

.bar-fill {
  height: 100%;
  border-radius: inherit;
  transition: width 0.3s;
}

.bar-fill.before {
  background: #94a3b8;
}

.bar-fill.after {
  background: #1e40af;
}

/* Comparison chart */

.comparison-chart {
  padding: 18px;
  background: #fbfcff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  margin-bottom: 22px;
}

.comparison-metric {
  padding: 15px 0;
  border-top: 1px solid #edf0f5;
}

.comparison-metric-title {
  margin-bottom: 11px;
  font-size: 12px;
  font-weight: 700;
}

.comparison-bar-row {
  display: grid;
  grid-template-columns: 18px 1fr 65px;
  gap: 10px;
  align-items: center;
  margin-top: 8px;
  font-size: 11px;
}

.comparison-bar-row > span {
  color: #64748b;
}

.comparison-bar-row strong {
  text-align: right;
}

.comparison-fill {
  height: 100%;
  border-radius: inherit;
  transition: width 0.3s;
}

.fill-a {
  background: #1e40af;
}

.fill-b {
  background: #64748b;
}

/* Tables */

.metric-table-wrapper,
.history-table-wrapper {
  overflow-x: auto;
}

.metric-table,
.history-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 11px;
}

.metric-table th,
.metric-table td,
.history-table th,
.history-table td {
  padding: 13px 12px;
  border-bottom: 1px solid #e5e7eb;
  text-align: left;
  white-space: nowrap;
}

.metric-table th,
.history-table th {
  background: var(--color-slate-50);
  color: var(--color-text-muted);
  font-weight: 600;
  letter-spacing: 0.3px;
}

.metric-name {
  font-weight: 600;
}

.positive {
  color: #10b981;
  font-weight: 700;
}

.negative {
  color: #dc2626;
  font-weight: 700;
}

.text-button {
  border: 0;
  background: transparent;
  color: #1e40af;
  font-size: 11px;
  cursor: pointer;
  white-space: nowrap;
}

.text-button:hover {
  color: #1e3a8a;
  text-decoration: underline;
}

/* Trend */

.trend-list {
  display: flex;
  flex-direction: column;
}

.trend-row {
  display: grid;
  grid-template-columns: 28px 150px 1fr 80px minmax(100px, 220px);
  align-items: center;
  gap: 14px;
  padding: 13px 0;
  border-bottom: 1px solid #f1f5f9;
}

.trend-index {
  width: 25px;
  height: 25px;
  display: grid;
  place-items: center;
  border-radius: 6px;
  background: #eff6ff;
  color: #1e40af;
  font-size: 10px;
  font-weight: 700;
}

.trend-info {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}

.trend-info strong {
  font-size: 11px;
}

.trend-info span,
.trend-parameters {
  color: #94a3b8;
  font-size: 10px;
}

.trend-value {
  font-size: 12px;
  font-weight: 700;
  text-align: right;
}

.trend-bar-track {
  height: 8px;
}

.trend-bar {
  height: 100%;
  border-radius: inherit;
  background: #1e40af;
}

/* Status */

.status-pill {
  display: inline-block;
  padding: 5px 9px;
  border-radius: 999px;
  font-size: 10px;
}

.status-complete {
  background: #d1fae5;
  color: #047857;
}

.status-pending {
  background: #fef3c7;
  color: #b45309;
}

/* Empty/loading */

.loading-state,
.empty-state {
  text-align: center;
  padding: 45px 20px;
  color: #94a3b8;
  font-size: 13px;
}

.empty-state h3 {
  color: #334155;
  font-size: 15px;
  margin: 12px 0 7px;
}

.empty-state p {
  font-size: 12px;
  margin: 0 0 17px;
}

.empty-state.compact {
  padding: 28px 20px;
}

.empty-icon {
  font-size: 30px;
}

/* Toast */

.toast {
  position: fixed;
  right: 25px;
  bottom: 25px;
  z-index: 200;
  padding: 13px 20px;
  border-radius: var(--radius-md);
  background: var(--color-success-700);
  color: #fff;
  font-size: 13px;
  box-shadow: var(--shadow-lg);
  animation: slide-up 0.25s var(--ease-out);
}

.toast.error {
  background: #b91c1c;
}

/* Responsive */

@media (max-width: 1150px) {
  .stats-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .impact-summary {
    grid-template-columns: 1fr 35px 1fr;
  }

  .impact-delta {
    grid-column: 1 / -1;
  }
}

@media (max-width: 760px) {
  .sidebar {
    display: none;
  }

  .topbar {
    padding: 16px 20px;
  }

  .topbar h1{
    font-size: 17px;
  }

  .page-content {
    padding: 20px 14px 40px;
  }

  .panel {
    padding: 17px;
  }

  .stats-grid {
    gap: 10px;
  }

  .stat-card {
    padding: 14px;
  }

  .stat-value {
    font-size: 21px;
  }

  .dataset-selector {
    align-items: stretch;
    flex-direction: column;
    gap: 17px;
  }

  .dataset-selector > .form-field {
    width: 100%;
  }

  .dataset-summary {
    gap: 18px;
  }

  .compare-selectors {
    grid-template-columns: 1fr;
  }

  .impact-summary {
    grid-template-columns: 1fr 25px 1fr;
  }

  .impact-card {
    padding: 12px;
  }

  .impact-card strong {
    font-size: 20px;
  }

  .trend-row {
    grid-template-columns: 25px 1fr 65px;
    gap: 9px;
  }

  .trend-parameters {
    display: none;
  }

  .trend-bar-track {
    grid-column: 2 / -1;
  }

  .intro-banner {
    align-items: flex-start;
    padding: 15px;
  }
}
</style>
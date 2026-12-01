
<script setup lang="ts">
import AppIcon from '../components/AppIcon.vue'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  getEvaluationRunDetail,
  getEvaluationDataset,
  exportEvaluationReport,
} from '../api/evaluation'
import type {
  EvaluationRunDetail,
  EvaluationQuestion,
  EvaluationRunItem,
  EvaluationResultItem,
} from '../api/evaluation'

const route = useRoute()
const router = useRouter()

const loading = ref(false)
const errorMessage = ref('')
const run = ref<EvaluationRunDetail | null>(null)
const questions = ref<EvaluationQuestion[]>([])
const selectedQuestionId = ref('')
const filterMode = ref<'all' | 'failed' | 'degraded'>('all')
const exporting = ref(false)

/**
 * 导出评估报告（Markdown），包含运行参数、指标口径、诊断与逐题明细。
 */
async function exportReport() {
  if (!run.value || exporting.value) return

  exporting.value = true

  try {
    const content = await exportEvaluationReport(runId.value, 'markdown')

    const blob = new Blob([content], {
      type: 'text/markdown;charset=utf-8',
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')

    link.href = url
    link.download = `evaluation-${runId.value}.md`
    document.body.appendChild(link)
    link.click()

    link.remove()
    URL.revokeObjectURL(url)
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : '导出评估报告失败'
  } finally {
    exporting.value = false
  }
}

const runId = computed(() => String(route.params.runId || ''))

const questionMap = computed(() => {
  const map = new Map<string, EvaluationQuestion>()
  questions.value.forEach(question => map.set(question.id, question))
  return map
})

function getQuestion(item: EvaluationRunItem) {
  return questionMap.value.get(item.question_id)
}

function getQuestionText(item: EvaluationRunItem) {
  return getQuestion(item)?.question || `问题 ${item.question_id}`
}

function getLabels(item: EvaluationRunItem) {
  return getQuestion(item)?.relevance_labels || []
}

function getMetricEntries(metrics: Record<string, number>) {
  return Object.entries(metrics || {})
}

function metricLabel(key: string) {
  // 仅覆盖后端实际计算的指标，避免出现未实现的指标名
  const labels: Record<string, string> = {
    precision: 'Precision',
    recall: 'Recall',
    mrr: 'MRR',
    ndcg: 'NDCG',
  }

  const [base, suffix] = key.toLowerCase().split('@')

  const display = labels[base]

  if (!display) return key

  return suffix ? `${display}@${suffix}` : display
}

function formatMetric(value: number | null | undefined) {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return '-'
  }

  return value.toFixed(4)
}

function formatScore(value: number | null | undefined) {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return '-'
  }

  return value.toFixed(4)
}

function getGradeLabel(grade: number) {
  const labels: Record<number, string> = {
    0: '不相关',
    1: '弱相关',
    2: '相关',
    3: '高度相关',
  }

  return labels[grade] || `等级 ${grade}`
}

function getGradeClass(grade: number) {
  if (grade >= 3) return 'grade-high'
  if (grade === 2) return 'grade-medium'
  if (grade === 1) return 'grade-low'
  return 'grade-none'
}

function getResultChunkId(result: EvaluationResultItem) {
  return String(result.chunk_id || '')
}

function getResultMetadata(result: EvaluationResultItem) {
  return result.metadata || {}
}

function getMetadataText(
  result: EvaluationResultItem,
  key: string,
  fallback = '-',
) {
  const value = getResultMetadata(result)[key]

  if (value === null || value === undefined || value === '') {
    return fallback
  }

  return String(value)
}

function getResultFileName(result: EvaluationResultItem) {
  return getMetadataText(
    result,
    'file_name',
    getMetadataText(result, 'filename', '未知文档'),
  )
}

function getResultContent(result: EvaluationResultItem) {
  return getMetadataText(
    result,
    'content',
    getMetadataText(result, 'text', '当前结果未保存文本内容'),
  )
}

function getRelevantLabels(item: EvaluationRunItem) {
  return getLabels(item).filter(label => label.relevance_grade > 0)
}

function getRelevantChunkIds(item: EvaluationRunItem) {
  return new Set(
    getRelevantLabels(item).map(label => label.chunk_id),
  )
}

function isRelevantResult(
  result: EvaluationResultItem,
  item: EvaluationRunItem,
) {
  return getRelevantChunkIds(item).has(getResultChunkId(result))
}

function getMissingRelevantChunks(item: EvaluationRunItem) {
  const retrievedIds = new Set(
    item.retrieved_results.map(getResultChunkId),
  )

  return getRelevantLabels(item).filter(
    label => !retrievedIds.has(label.chunk_id),
  )
}

/**
 * 已被初始检索召回，但没有进入重排结果的相关 Chunk。
 * 这可能与 rerank_top_n 截断有关，也可能与重排阶段的数据处理有关，
 * 不能仅凭结果断定具体原因。
 */
function getExcludedRelevantChunks(item: EvaluationRunItem) {
  const rerankedIds = new Set(
    item.reranked_results.map(getResultChunkId),
  )

  return getRelevantLabels(item).filter(label => {
    const retrieved = item.retrieved_results.some(
      result => getResultChunkId(result) === label.chunk_id,
    )

    return retrieved && !rerankedIds.has(label.chunk_id)
  })
}

function getRankChanges(item: EvaluationRunItem) {
  const before = new Map<string, number>()
  const after = new Map<string, number>()

  item.retrieved_results.forEach((result, index) => {
    const rank = result.original_rank ?? index + 1
    before.set(getResultChunkId(result), rank)
  })

  item.reranked_results.forEach((result, index) => {
    const rank = result.rerank_rank ?? index + 1
    after.set(getResultChunkId(result), rank)
  })

  return getRelevantLabels(item).map(label => {
    const beforeRank = before.get(label.chunk_id)
    const afterRank = after.get(label.chunk_id)

    let status: 'missing' | 'excluded' | 'improved' | 'degraded' | 'unchanged'

    if (beforeRank === undefined) {
      status = 'missing'
    } else if (afterRank === undefined) {
      status = 'excluded'
    } else if (afterRank < beforeRank) {
      status = 'improved'
    } else if (afterRank > beforeRank) {
      status = 'degraded'
    } else {
      status = 'unchanged'
    }

    return {
      chunkId: label.chunk_id,
      documentId: label.document_id,
      grade: label.relevance_grade,
      beforeRank: beforeRank ?? null,
      afterRank: afterRank ?? null,
      status,
    }
  })
}

function getDegradedChunks(item: EvaluationRunItem) {
  return getRankChanges(item)
    .filter(change => change.status === 'degraded')
    .map(change => ({
      chunkId: change.chunkId,
      beforeRank: change.beforeRank as number,
      afterRank: change.afterRank as number,
    }))
}

function getImprovedChunks(item: EvaluationRunItem) {
  return getRankChanges(item).filter(
    change => change.status === 'improved',
  )
}

function hasFailure(item: EvaluationRunItem) {
  return getMissingRelevantChunks(item).length > 0 ||
    getExcludedRelevantChunks(item).length > 0
}

function hasDegradation(item: EvaluationRunItem) {
  return getDegradedChunks(item).length > 0
}

const items = computed(() => run.value?.items || [])

const filteredItems = computed(() => {
  let result = items.value

  if (filterMode.value === 'failed') {
    result = result.filter(hasFailure)
  } else if (filterMode.value === 'degraded') {
    result = result.filter(hasDegradation)
  }

  return result
})

const selectedItem = computed(() => {
  return (
    items.value.find(item => item.question_id === selectedQuestionId.value) ||
    filteredItems.value[0] ||
    null
  )
})

const failureCount = computed(() => {
  return items.value.filter(hasFailure).length
})

const degradationCount = computed(() => {
  return items.value.filter(hasDegradation).length
})

const averageMetricChanges = computed(() => {
  if (!items.value.length) return []

  const keys = new Set<string>()

  items.value.forEach(item => {
    Object.keys(item.retrieval_metrics || {}).forEach(key => keys.add(key))
    Object.keys(item.reranked_metrics || {}).forEach(key => keys.add(key))
  })

  return Array.from(keys).map(key => {
    const beforeValues = items.value
      .map(item => item.retrieval_metrics?.[key])
      .filter(value => typeof value === 'number' && Number.isFinite(value))

    const afterValues = items.value
      .map(item => item.reranked_metrics?.[key])
      .filter(value => typeof value === 'number' && Number.isFinite(value))

    const before = beforeValues.length
      ? beforeValues.reduce((sum, value) => sum + value, 0) /
        beforeValues.length
      : null

    const after = afterValues.length
      ? afterValues.reduce((sum, value) => sum + value, 0) /
        afterValues.length
      : null

    return {
      key,
      label: metricLabel(key),
      before,
      after,
      change:
        before !== null && after !== null ? after - before : null,
    }
  })
})

/**
 * 根据当前题目的相关性标注和两阶段结果生成诊断。
 * 这些是排查方向，不代表已经确认的根因。
 */
function getDiagnosticFindings(item: EvaluationRunItem) {
  const findings: Array<{
    type: 'danger' | 'warning' | 'info' | 'success'
    title: string
    description: string
    suggestions: string[]
  }> = []

  const missing = getMissingRelevantChunks(item)
  const excluded = getExcludedRelevantChunks(item)
  const degraded = getDegradedChunks(item)
  const improved = getImprovedChunks(item)

  if (missing.length) {
    findings.push({
      type: 'danger',
      title: '初始检索阶段存在相关文档漏召回',
      description: `${missing.length} 个已标注相关的 Chunk 没有出现在初始检索结果中。问题发生在 Reranker 之前，单纯调整重排模型无法找回这些结果。`,
      suggestions: [
        '检查问题与目标文档的语义表达差异，确认 Embedding 是否能捕获该类表达。',
        '检查 Top K 是否过小，必要时提高候选召回数量。',
        '检查关键词检索是否覆盖了问题中的关键实体、术语和专有名词。',
        '检查文档切分方式，确认相关信息没有被切分到难以独立检索的 Chunk。',
      ],
    })
  }

  if (excluded.length) {
    findings.push({
      type: 'warning',
      title: '相关文档进入初始结果，但未进入重排结果',
      description: `${excluded.length} 个相关 Chunk 已被初始检索召回，却没有出现在最终重排结果中。需要重点检查候选截断和重排阶段的输入输出。`,
      suggestions: [
        '检查 rerank_top_n 是否过小，导致相关候选在最终结果中被截断。',
        '检查 Reranker 实际接收到的候选列表，确认相关 Chunk 是否参与评分。',
        '检查重排服务返回结果数量及其与原始 Chunk ID 的对应关系。',
      ],
    })
  }

  if (degraded.length) {
    findings.push({
      type: 'warning',
      title: 'Reranker 将部分相关文档排到了更靠后的位置',
      description: `${degraded.length} 个相关 Chunk 在重排后的排名低于初始排名。建议结合问题表达和重排分数检查模型排序质量。`,
      suggestions: [
        '抽查排名下降的相关 Chunk，判断其内容是否确实回答了问题。',
        '检查 Reranker 的 query-document 输入是否完整，是否存在文本截断。',
        '对比多个相关性等级的样本，观察高相关文档是否也出现排名下降。',
        '使用更多人工标注样本评估 Reranker，而不是只根据单个问题调整参数。',
      ],
    })
  }

  if (
    !missing.length &&
    !excluded.length &&
    !degraded.length &&
    improved.length
  ) {
    findings.push({
      type: 'success',
      title: '相关文档重排表现良好',
      description: `${improved.length} 个相关 Chunk 的排名得到提升，当前没有发现相关文档漏召回或排名下降。`,
      suggestions: [
        '保留当前配置作为后续实验的对照基线。',
        '继续观察其他问题类型，确认效果是否具有稳定性。',
      ],
    })
  }

  if (
    !missing.length &&
    !excluded.length &&
    !degraded.length &&
    !improved.length
  ) {
    findings.push({
      type: 'info',
      title: '当前题目未发现明显异常',
      description: '根据现有相关性标注和保存的检索结果，暂未发现漏召回或排名变化异常。',
      suggestions: [
        '检查相关性标注是否覆盖了该问题的全部有效答案。',
        '如果该问题的结果数量较少，可补充更多标注样本后再评估。',
      ],
    })
  }

  return findings
}

async function loadData() {
  if (!runId.value) {
    errorMessage.value = '缺少评估运行 ID'
    return
  }

  loading.value = true
  errorMessage.value = ''

  try {
    const runResponse = await getEvaluationRunDetail(runId.value)
    const detail = runResponse as unknown as EvaluationRunDetail

    run.value = detail

    const datasetResponse = await getEvaluationDataset(detail.dataset_id)
    const dataset = datasetResponse as unknown as {
      questions?: EvaluationQuestion[]
    }

    questions.value = dataset.questions || []

    if (detail.items?.length) {
      selectedQuestionId.value = detail.items[0].question_id
    } else {
      selectedQuestionId.value = ''
    }
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : '加载评估详情失败'
  } finally {
    loading.value = false
  }
}

function selectQuestion(item: EvaluationRunItem) {
  selectedQuestionId.value = item.question_id
}

function backToAnalytics() {
  router.push('/evaluation/analytics')
}

function formatDate(value: string) {
  if (!value) return '-'

  return new Date(value).toLocaleString()
}

onMounted(loadData)
</script>

<template>
  <div class="evaluation-detail-page">
    <header class="page-header">
      <div class="title-row">
        <button class="back-button" @click="backToAnalytics">
          ← 返回实验分析
        </button>
        <span class="header-icon"><AppIcon name="chart-line" :size="20" /></span>
        <div class="title-text">
          <h1>逐题评估详情</h1>
          <p>分析每道问题的检索命中、重排效果和失败原因</p>
        </div>
      </div>

      <div class="header-actions">
        <button
          class="export-button"
          :disabled="exporting || !run"
          @click="exportReport"
        >
          {{ exporting ? '导出中...' : '导出报告' }}
        </button>

        <button class="refresh-button" :disabled="loading" @click="loadData">
          {{ loading ? '加载中...' : '刷新数据' }}
        </button>
      </div>
    </header>

    <div v-if="loading" class="state-card">
      正在加载评估详情...
    </div>

    <div v-else-if="errorMessage" class="state-card error-state">
      {{ errorMessage }}
    </div>

    <template v-else-if="run">
      <section class="run-info">
        <div>
          <span class="info-label">评估运行 ID</span>
          <strong>{{ run.id }}</strong>
        </div>
        <div>
          <span class="info-label">执行时间</span>
          <strong>{{ formatDate(run.created_at) }}</strong>
        </div>
        <div>
          <span class="info-label">执行状态</span>
          <strong>{{ run.status }}</strong>
        </div>
        <div>
          <span class="info-label">测试问题数</span>
          <strong>{{ run.question_count }}</strong>
        </div>
      </section>

      <section class="overview-grid">
        <div class="overview-card">
          <span>测试问题</span>
          <strong>{{ items.length }}</strong>
        </div>
        <div class="overview-card danger-card">
          <span>存在召回或重排问题</span>
          <strong>{{ failureCount }}</strong>
        </div>
        <div class="overview-card warning-card">
          <span>相关文档排名下降</span>
          <strong>{{ degradationCount }}</strong>
        </div>
        <div class="overview-card">
          <span>相关性标注总数</span>
          <strong>
            {{ questions.reduce((sum, q) => sum + (q.relevance_labels?.length || 0), 0) }}
          </strong>
        </div>
      </section>

      <section class="panel">
        <div class="section-heading">
          <div>
            <h2>整体指标变化</h2>
            <p>当前评估运行中，各题目指标的平均值</p>
          </div>
        </div>

        <div v-if="averageMetricChanges.length" class="metric-table-wrap">
          <table class="metric-table">
            <thead>
              <tr>
                <th>指标</th>
                <th>重排前</th>
                <th>重排后</th>
                <th>变化</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="metric in averageMetricChanges" :key="metric.key">
                <td>{{ metric.label }}</td>
                <td>{{ formatMetric(metric.before) }}</td>
                <td>{{ formatMetric(metric.after) }}</td>
                <td
                  :class="{
                    positive: metric.change !== null && metric.change > 0,
                    negative: metric.change !== null && metric.change < 0,
                  }"
                >
                  {{
                    metric.change === null
                      ? '-'
                      : `${metric.change > 0 ? '+' : ''}${metric.change.toFixed(4)}`
                  }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-else class="empty-tip">
          暂无可展示的指标
        </div>
      </section>

      <section class="analysis-layout">
        <aside class="question-panel panel">
          <div class="section-heading">
            <div>
              <h2>测试问题</h2>
              <p>{{ filteredItems.length }} / {{ items.length }} 道</p>
            </div>
          </div>

          <div class="filter-tabs">
            <button
              :class="{ active: filterMode === 'all' }"
              @click="filterMode = 'all'"
            >
              全部
            </button>
            <button
              :class="{ active: filterMode === 'failed' }"
              @click="filterMode = 'failed'"
            >
              召回/重排异常
            </button>
            <button
              :class="{ active: filterMode === 'degraded' }"
              @click="filterMode = 'degraded'"
            >
              排名下降
            </button>
          </div>

          <div v-if="filteredItems.length" class="question-list">
            <button
              v-for="(item, index) in filteredItems"
              :key="item.id"
              class="question-item"
              :class="{
                selected: selectedQuestionId === item.question_id,
              }"
              @click="selectQuestion(item)"
            >
              <div class="question-item-top">
                <span>问题 {{ index + 1 }}</span>
                <span v-if="hasFailure(item)" class="status-tag danger">
                  召回/重排异常
                </span>
                <span
                  v-else-if="hasDegradation(item)"
                  class="status-tag warning"
                >
                  排名下降
                </span>
                <span v-else class="status-tag success">
                  正常
                </span>
              </div>
              <p>{{ getQuestionText(item) }}</p>
              <small>
                {{ getLabels(item).length }} 条相关性标注
              </small>
            </button>
          </div>

          <div v-else class="empty-tip">
            当前筛选条件下没有问题
          </div>
        </aside>

        <main v-if="selectedItem" class="detail-panel">
          <section class="panel question-detail">
            <div class="section-heading">
              <div>
                <h2>问题详情</h2>
                <p>问题 ID：{{ selectedItem.question_id }}</p>
              </div>
            </div>

            <div class="question-content">
              {{ getQuestionText(selectedItem) }}
            </div>

            <h3>相关性标注</h3>

            <div v-if="getLabels(selectedItem).length" class="label-list">
              <div
                v-for="label in getLabels(selectedItem)"
                :key="label.id"
                class="label-item"
              >
                <div>
                  <strong>{{ label.chunk_id }}</strong>
                  <small v-if="label.document_id">
                    文档 ID：{{ label.document_id }}
                  </small>
                </div>
                <span :class="['grade-tag', getGradeClass(label.relevance_grade)]">
                  {{ getGradeLabel(label.relevance_grade) }}
                </span>
              </div>
            </div>

            <div v-else class="empty-tip">
              该问题尚未添加相关性标注
            </div>
          </section>

          <section class="panel">
            <div class="section-heading">
              <div>
                <h2>单题指标对比</h2>
                <p>重排前与重排后的评估指标</p>
              </div>
            </div>

            <div class="metric-table-wrap">
              <table class="metric-table">
                <thead>
                  <tr>
                    <th>指标</th>
                    <th>重排前</th>
                    <th>重排后</th>
                    <th>变化</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="metric in getMetricEntries(selectedItem.retrieval_metrics)"
                    :key="metric[0]"
                  >
                    <td>{{ metricLabel(metric[0]) }}</td>
                    <td>{{ formatMetric(metric[1]) }}</td>
                    <td>
                      {{
                        formatMetric(
                          selectedItem.reranked_metrics?.[metric[0]],
                        )
                      }}
                    </td>
                    <td
                      :class="{
                        positive:
                          selectedItem.reranked_metrics?.[metric[0]] !== undefined &&
                          selectedItem.reranked_metrics[metric[0]] - metric[1] > 0,
                        negative:
                          selectedItem.reranked_metrics?.[metric[0]] !== undefined &&
                          selectedItem.reranked_metrics[metric[0]] - metric[1] < 0,
                      }"
                    >
                      {{
                        selectedItem.reranked_metrics?.[metric[0]] === undefined
                          ? '-'
                          : (
                              selectedItem.reranked_metrics[metric[0]] -
                              metric[1]
                            ).toFixed(4)
                      }}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <section class="panel failure-panel">
            <div class="section-heading">
              <div>
                <h2>未召回与重排诊断</h2>
                <p>区分初始检索漏召回、重排候选截断和排名变化</p>
              </div>
            </div>

            <div
              v-if="getMissingRelevantChunks(selectedItem).length"
              class="finding finding-danger"
            >
              <strong>第一阶段：初始检索未召回相关文档</strong>
              <p>
                {{ getMissingRelevantChunks(selectedItem).length }}
                个相关 Chunk 没有进入初始检索结果。这类问题发生在 Reranker 之前。
              </p>
              <ul>
                <li
                  v-for="label in getMissingRelevantChunks(selectedItem)"
                  :key="label.id"
                >
                  {{ label.chunk_id }} — {{ getGradeLabel(label.relevance_grade) }}
                </li>
              </ul>
            </div>

            <div
              v-if="getExcludedRelevantChunks(selectedItem).length"
              class="finding finding-warning"
            >
              <strong>第二阶段：相关文档未进入重排结果</strong>
              <p>
                {{ getExcludedRelevantChunks(selectedItem).length }}
                个相关 Chunk 已经被初始检索召回，但没有出现在重排结果中。
              </p>
              <ul>
                <li
                  v-for="label in getExcludedRelevantChunks(selectedItem)"
                  :key="label.id"
                >
                  {{ label.chunk_id }} — {{ getGradeLabel(label.relevance_grade) }}
                </li>
              </ul>
            </div>

            <div
              v-if="getRankChanges(selectedItem).length"
              class="rank-change-table-wrap"
            >
              <h3>相关 Chunk 排名变化</h3>
              <table class="metric-table">
                <thead>
                  <tr>
                    <th>Chunk ID</th>
                    <th>相关性</th>
                    <th>初始排名</th>
                    <th>重排排名</th>
                    <th>结果</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="change in getRankChanges(selectedItem)"
                    :key="change.chunkId"
                  >
                    <td class="chunk-id-cell">{{ change.chunkId }}</td>
                    <td>{{ getGradeLabel(change.grade) }}</td>
                    <td>{{ change.beforeRank ?? '未召回' }}</td>
                    <td>{{ change.afterRank ?? '未进入重排' }}</td>
                    <td>
                      <span
                        v-if="change.status === 'improved'"
                        class="status-tag success"
                      >
                        排名上升
                      </span>
                      <span
                        v-else-if="change.status === 'degraded'"
                        class="status-tag danger"
                      >
                        排名下降
                      </span>
                      <span
                        v-else-if="change.status === 'excluded'"
                        class="status-tag warning"
                      >
                        未进入重排
                      </span>
                      <span
                        v-else-if="change.status === 'missing'"
                        class="status-tag danger"
                      >
                        初始未召回
                      </span>
                      <span v-else class="status-tag success">
                        排名不变
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div
              v-if="getDegradedChunks(selectedItem).length"
              class="finding finding-warning"
            >
              <strong>发现相关文档重排后排名下降</strong>
              <ul>
                <li
                  v-for="chunk in getDegradedChunks(selectedItem)"
                  :key="chunk.chunkId"
                >
                  {{ chunk.chunkId }}：
                  第 {{ chunk.beforeRank }} 名 →
                  第 {{ chunk.afterRank }} 名
                </li>
              </ul>
            </div>

            <div
              v-if="
                !getMissingRelevantChunks(selectedItem).length &&
                !getExcludedRelevantChunks(selectedItem).length &&
                !getDegradedChunks(selectedItem).length
              "
              class="finding finding-success"
            >
              当前未发现相关文档漏召回、未进入重排或排名下降。
            </div>
          </section>

          <section class="panel recommendation-panel">
            <div class="section-heading">
              <div>
                <h2>问题级优化建议</h2>
                <p>根据当前样本表现生成的排查方向，并非已确认根因</p>
              </div>
            </div>

            <article
              v-for="(finding, index) in getDiagnosticFindings(selectedItem)"
              :key="`${finding.title}-${index}`"
              :class="['diagnostic-card', `diagnostic-${finding.type}`]"
            >
              <strong>{{ finding.title }}</strong>
              <p>{{ finding.description }}</p>
              <div class="suggestion-title">建议排查</div>
              <ol>
                <li
                  v-for="suggestion in finding.suggestions"
                  :key="suggestion"
                >
                  {{ suggestion }}
                </li>
              </ol>
            </article>
          </section>

          <section class="panel">
            <div class="section-heading">
              <div>
                <h2>初始检索结果</h2>
                <p>
                  共 {{ selectedItem.retrieved_results.length }} 条
                </p>
              </div>
            </div>

            <div
              v-if="selectedItem.retrieved_results.length"
              class="result-list"
            >
              <article
                v-for="(result, index) in selectedItem.retrieved_results"
                :key="result.chunk_id"
                class="result-card"
              >
                <div class="result-header">
                  <div>
                    <strong>原始排名 #{{ result.original_rank ?? index + 1 }}</strong>
                    <span
                      v-if="isRelevantResult(result, selectedItem)"
                      class="status-tag success"
                    >
                      已标注相关
                    </span>
                  </div>
                  <span class="score">
                    相似度 {{ formatScore(result.similarity) }}
                  </span>
                </div>

                <div class="result-meta">
                  <span>{{ getResultFileName(result) }}</span>
                  <span>Chunk：{{ result.chunk_id }}</span>
                </div>

                <div class="result-scores">
                  <span>关键词分：{{ formatScore(result.keyword_score) }}</span>
                  <span>融合分：{{ formatScore(result.hybrid_score) }}</span>
                </div>

                <p class="result-content">
                  {{ getResultContent(result) }}
                </p>
              </article>
            </div>

            <div v-else class="empty-tip">
              没有初始检索结果
            </div>
          </section>

          <section class="panel">
            <div class="section-heading">
              <div>
                <h2>Reranker 重排结果</h2>
                <p>
                  共 {{ selectedItem.reranked_results.length }} 条
                </p>
              </div>
            </div>

            <div
              v-if="selectedItem.reranked_results.length"
              class="result-list"
            >
              <article
                v-for="(result, index) in selectedItem.reranked_results"
                :key="result.chunk_id"
                class="result-card"
              >
                <div class="result-header">
                  <div>
                    <strong>重排排名 #{{ result.rerank_rank ?? index + 1 }}</strong>
                    <span
                      v-if="isRelevantResult(result, selectedItem)"
                      class="status-tag success"
                    >
                      已标注相关
                    </span>
                  </div>
                  <span class="score">
                    Rerank 分：{{ formatScore(result.rerank_score) }}
                  </span>
                </div>

                <div class="result-meta">
                  <span>{{ getResultFileName(result) }}</span>
                  <span>Chunk：{{ result.chunk_id }}</span>
                </div>

                <div class="result-scores">
                  <span>
                    原始排名：{{ result.original_rank ?? '未记录' }}
                  </span>
                  <span>
                    重排排名：{{ result.rerank_rank ?? index + 1 }}
                  </span>
                </div>

                <p class="result-content">
                  {{ getResultContent(result) }}
                </p>
              </article>
            </div>

            <div v-else class="empty-tip">
              没有重排结果
            </div>
          </section>
        </main>

        <main v-else class="panel empty-detail">
          请选择一道测试问题查看详情
        </main>
      </section>

      <section class="panel parameters-panel">
        <h2>本次评估参数</h2>
        <div class="parameter-list">
          <div>
            <span>Top K</span>
            <strong>{{ run.parameters?.top_k ?? '-' }}</strong>
          </div>
          <div>
            <span>最小相似度</span>
            <strong>{{ run.parameters?.min_similarity ?? '-' }}</strong>
          </div>
          <div>
            <span>Rerank Top N</span>
            <strong>{{ run.parameters?.rerank_top_n ?? '-' }}</strong>
          </div>
          <div>
            <span>指标 K</span>
            <strong>{{ run.parameters?.metric_k ?? '-' }}</strong>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.evaluation-detail-page {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  max-width: 1260px;
  width: 100%;
  margin: 0 auto;
  padding: 4px 12px 48px;
  color: var(--color-text);
  box-sizing: border-box;
}

.page-header,
.section-heading,
.result-header,
.question-item-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
}

.page-header {
  min-height: 74px;
  margin: 0 0 24px;
  padding: 14px 26px;
  flex-wrap: wrap;
  row-gap: 12px;
  border-radius: var(--radius-cards);
  background: var(--clay-card-bg);
  box-shadow: var(--clay-shadow-card);
}

.title-row {
  flex: 1 1 auto;
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
}

.back-button,
.header-actions button {
  white-space: nowrap;
}

.header-icon {
  flex-shrink: 0;
}

.title-text {
  min-width: 0;
}

.page-header h1 {
  margin: 0 0 3px;
  font-size: 22px;
  font-weight: 800;
  letter-spacing: -0.01em;
  color: var(--color-amber-strong);
}

.page-header p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13.5px;
  font-weight: 600;
}

.section-heading p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13.5px;
  font-weight: 600;
}

.back-button {
  background: var(--clay-btn-cream-bg);
  color: var(--color-text-strong);
  font-size: 13.5px;
  padding: 10px 18px;
  box-shadow: var(--clay-shadow-soft);
}

.back-button:hover {
  background: var(--clay-card-lavender-bg);
  color: var(--color-lavender-ink);
  box-shadow: var(--clay-shadow-soft-hover);
}

.refresh-button {
  background: var(--clay-btn-pink-bg);
  color: #ffffff;
  font-size: 14px;
  font-weight: 800;
  padding: 11px 22px;
  text-shadow: 0 1px 2px rgba(124, 63, 88, 0.24);
  box-shadow: var(--clay-shadow-pink);
}

.refresh-button:hover:not(:disabled) {
  background: var(--clay-btn-pink-hover-bg);
  box-shadow: var(--clay-shadow-pink-hover);
}

.header-actions {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 12px;
}

.export-button {
  background: var(--clay-btn-sky-bg);
  color: var(--color-sky-ink);
  font-size: 14px;
  padding: 11px 20px;
  box-shadow: var(--clay-shadow-soft);
}

.export-button:hover:not(:disabled) {
  box-shadow: var(--clay-shadow-soft-hover);
}

button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.state-card,
.panel,
.run-info,
.overview-card {
  background: var(--clay-card-bg);
  border: 0;
  border-radius: var(--radius-cards);
  box-shadow: var(--clay-shadow-card);
}

.state-card {
  padding: 40px;
  text-align: center;
  font-weight: 700;
  color: var(--color-text-muted);
}

.error-state {
  background: var(--clay-card-peach-bg);
  color: var(--color-peach-ink);
}

.run-info {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 18px;
  padding: 24px 28px;
  margin-bottom: 24px;
}

.run-info > div {
  min-width: 0;
  padding: 14px 16px;
  border-radius: 20px;
  background: var(--clay-input-bg);
  box-shadow: var(--clay-shadow-input);
}

.info-label,
.overview-card span {
  display: block;
  color: var(--color-text-muted);
  font-size: 12.5px;
  font-weight: 700;
  margin-bottom: 8px;
}

.run-info strong {
  display: block;
  overflow-wrap: anywhere;
  font-size: 14px;
  font-weight: 800;
  color: var(--color-text-strong);
}

.overview-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 24px;
  margin-bottom: 28px;
}

.overview-card {
  padding: 24px;
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring);
}

.overview-card:nth-child(1) {
  background: var(--clay-card-sky-bg);
}

.overview-card:nth-child(4) {
  background: var(--clay-card-lavender-bg);
}

.overview-card:hover {
  transform: translateY(-4px);
  box-shadow: var(--clay-shadow-card-hover);
}

.overview-card strong {
  font-size: 30px;
  font-weight: 800;
  color: var(--color-amber-strong);
}

.danger-card {
  background: var(--clay-card-peach-bg);
}

.danger-card strong {
  color: var(--color-peach-ink);
}

.warning-card {
  background: var(--clay-card-lemon-bg);
}

.warning-card strong {
  color: var(--color-lemon-ink);
}

.panel {
  padding: 26px 28px;
  margin-bottom: 24px;
  min-width: 0;
}

.section-heading {
  margin-bottom: 20px;
}

.section-heading h2,
.panel h2 {
  font-size: 20px;
  font-weight: 800;
  color: var(--color-amber-strong);
  margin: 0 0 6px;
}

.panel h3 {
  font-size: 16px;
  font-weight: 800;
  color: var(--color-amber-strong);
  margin: 22px 0 12px;
}

.metric-table-wrap,
.rank-change-table-wrap {
  overflow-x: auto;
  border-radius: 22px;
  padding: 8px;
  background: rgba(255, 255, 255, 0.72);
  box-shadow: var(--clay-shadow-input);
}

.metric-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0 8px;
  font-size: 13.5px;
}

.metric-table th,
.metric-table td {
  padding: 12px 14px;
  text-align: left;
}

.metric-table th {
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.05em;
}

.metric-table tbody tr {
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
}

.metric-table tbody td:first-child {
  border-radius: 16px 0 0 16px;
}

.metric-table tbody td:last-child {
  border-radius: 0 16px 16px 0;
}

.chunk-id-cell {
  min-width: 150px;
  font-family: var(--font-mono);
  font-weight: 700;
  overflow-wrap: anywhere;
}

.positive {
  color: var(--color-mint-ink);
  font-weight: 800;
}

.negative {
  color: var(--color-peach-ink);
  font-weight: 800;
}

.analysis-layout {
  display: grid;
  grid-template-columns: 330px minmax(0, 1fr);
  gap: 24px;
  align-items: start;
}

.question-panel {
  position: sticky;
  top: 12px;
}

.filter-tabs {
  display: flex;
  gap: 6px;
  padding: 6px;
  border-radius: 20px;
  background: var(--clay-input-bg);
  box-shadow: var(--clay-shadow-input);
  margin-bottom: 16px;
}

.filter-tabs button {
  flex: 1;
  border: 0;
  background: transparent;
  color: var(--color-text-muted);
  padding: 9px 6px;
  border-radius: 15px;
  font-size: 12px;
  font-weight: 800;
  transition:
    background 280ms var(--clay-spring),
    color 240ms ease,
    box-shadow 280ms var(--clay-spring),
    transform 280ms var(--clay-spring);
}

.filter-tabs button:hover:not(.active) {
  color: var(--color-text-strong);
}

.filter-tabs button.active {
  color: #ffffff;
  background: var(--clay-btn-pink-bg);
  text-shadow: 0 1px 2px rgba(124, 63, 88, 0.22);
  box-shadow: var(--clay-shadow-pink);
}

.question-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-height: 700px;
  overflow-y: auto;
  padding: 4px;
}

.question-item {
  width: 100%;
  text-align: left;
  border: 0;
  border-radius: 22px;
  padding: 15px 16px;
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
  transition:
    transform 280ms var(--clay-spring),
    background 260ms ease,
    box-shadow 280ms var(--clay-spring);
}

.question-item:hover {
  transform: translateY(-2px);
  box-shadow: var(--clay-shadow-soft-hover);
}

.question-item.selected {
  background: var(--clay-card-lavender-bg);
  box-shadow:
    6px 6px 14px rgba(196, 181, 253, 0.42),
    -4px -4px 10px rgba(255, 255, 255, 0.85),
    inset 3px 3px 6px rgba(255, 255, 255, 0.7),
    inset -3px -3px 6px rgba(81, 53, 138, 0.12);
}

.question-item p {
  margin: 10px 0 8px;
  font-size: 13.5px;
  font-weight: 700;
  color: var(--color-text-strong);
  line-height: 1.6;
}

.question-item small,
.label-item small {
  color: var(--color-text-subtle);
  font-weight: 600;
}

.question-item-top {
  font-size: 12.5px;
  font-weight: 800;
  color: var(--color-amber-strong);
}

.status-tag,
.grade-tag {
  display: inline-block;
  padding: 4px 11px;
  border-radius: var(--radius-full);
  font-size: 11.5px;
  font-weight: 800;
  white-space: nowrap;
  box-shadow: var(--clay-shadow-badge);
}

.success,
.grade-high {
  background: var(--color-mint);
  color: var(--color-mint-ink);
}

.danger,
.grade-none {
  background: var(--color-peach);
  color: var(--color-peach-ink);
}

.warning,
.grade-low {
  background: var(--color-lemon);
  color: var(--color-lemon-ink);
}

.grade-medium {
  background: var(--color-sky);
  color: var(--color-sky-ink);
}

.question-content {
  padding: 18px 20px;
  background: var(--clay-input-bg);
  border-radius: 20px;
  box-shadow: var(--clay-shadow-input);
  color: var(--color-text-strong);
  font-size: 15px;
  font-weight: 700;
  line-height: 1.8;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.label-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.label-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 14px 18px;
  border: 0;
  border-radius: 20px;
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
}

.label-item strong,
.label-item small {
  display: block;
  overflow-wrap: anywhere;
}

.label-item strong {
  color: var(--color-text-strong);
  font-family: var(--font-mono);
  font-size: 13px;
}

.label-item small {
  margin-top: 4px;
}

.finding {
  padding: 18px 20px;
  border-radius: 22px;
  margin-bottom: 14px;
  font-size: 14px;
  font-weight: 600;
  box-shadow: var(--clay-shadow-badge);
}

.finding p {
  margin-top: 6px;
  line-height: 1.65;
}

.finding ul {
  margin-bottom: 0;
  padding-left: 20px;
  overflow-wrap: anywhere;
}

.finding-danger {
  background: var(--clay-card-peach-bg);
  color: var(--color-peach-ink);
}

.finding-warning {
  background: var(--clay-card-lemon-bg);
  color: var(--color-lemon-ink);
}

.finding-success {
  background: var(--clay-card-mint-bg);
  color: var(--color-mint-ink);
}

.diagnostic-card {
  padding: 20px 22px;
  border-radius: 24px;
  margin-bottom: 16px;
  font-size: 14px;
  line-height: 1.7;
  box-shadow: var(--clay-shadow-soft);
}

.diagnostic-card > strong {
  display: block;
  font-size: 15.5px;
  font-weight: 800;
}

.diagnostic-card p {
  margin: 8px 0;
}

.diagnostic-card ol {
  margin: 8px 0 0;
  padding-left: 22px;
}

.diagnostic-card li {
  margin: 6px 0;
}

.diagnostic-danger {
  background: var(--clay-card-peach-bg);
  color: var(--color-peach-ink);
}

.diagnostic-warning {
  background: var(--clay-card-lemon-bg);
  color: var(--color-lemon-ink);
}

.diagnostic-info {
  background: var(--clay-card-sky-bg);
  color: var(--color-sky-ink);
}

.diagnostic-success {
  background: var(--clay-card-mint-bg);
  color: var(--color-mint-ink);
}

.suggestion-title {
  margin-top: 12px;
  font-weight: 800;
}

.result-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.result-card {
  padding: 20px 22px;
  border: 0;
  border-radius: 24px;
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
  transition:
    transform 280ms var(--clay-spring),
    box-shadow 280ms var(--clay-spring);
}

.result-card:hover {
  transform: translateY(-2px);
  box-shadow: var(--clay-shadow-soft-hover);
}

.result-header > div,
.result-meta,
.result-scores {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.result-header {
  font-size: 14px;
  color: var(--color-text-strong);
}

.score {
  padding: 5px 12px;
  border-radius: var(--radius-full);
  background: var(--color-lavender-light);
  color: var(--color-lavender-ink);
  font-size: 12.5px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

.result-meta,
.result-scores {
  margin-top: 10px;
  color: var(--color-text-muted);
  font-size: 12.5px;
  font-weight: 600;
}

.result-content {
  margin: 14px 0 0;
  padding: 16px 18px;
  background: var(--clay-input-bg);
  border-radius: 18px;
  box-shadow: var(--clay-shadow-input);
  color: var(--color-text-strong);
  font-size: 13.5px;
  line-height: 1.75;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  max-height: 220px;
  overflow-y: auto;
}

.empty-tip,
.empty-detail {
  color: var(--color-text-subtle);
  text-align: center;
  padding: 28px 12px;
  font-size: 14px;
  font-weight: 700;
}

.parameter-list {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  margin-top: 18px;
}

.parameter-list > div {
  padding: 16px 18px;
  border-radius: 20px;
  background: var(--clay-input-bg);
  box-shadow: var(--clay-shadow-input);
}

.parameter-list span,
.parameter-list strong {
  display: block;
}

.parameter-list span {
  font-size: 12.5px;
  font-weight: 700;
  color: var(--color-text-muted);
  margin-bottom: 6px;
}

.parameter-list strong {
  font-size: 18px;
  font-weight: 800;
  color: var(--color-amber-strong);
}

@media (max-width: 1000px) {
  .analysis-layout {
    grid-template-columns: 1fr;
  }

  .question-panel {
    position: static;
  }

  .question-list {
    max-height: 320px;
  }
}

@media (max-width: 700px) {
  .evaluation-detail-page {
    padding: 4px 4px 36px;
  }

  .page-header {
    padding: 14px 18px;
    border-radius: 24px;
    align-items: flex-start;
  }

  .panel {
    padding: 20px;
    border-radius: 26px;
  }

  .run-info,
  .overview-grid,
  .parameter-list {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
  }

  .refresh-button {
    white-space: nowrap;
  }
}
</style>

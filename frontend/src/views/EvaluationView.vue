<template>
  <div class="evaluation-layout">
    <!-- 主区域 -->
    <main class="main-area">
      <header class="topbar">
        <div class="topbar-left">
          <span class="header-icon"><AppIcon name="chart-bar" :size="20" /></span>
          <div>
            <h1>RAG 评估管理</h1>
            <p class="header-desc">
              通过测试问题和相关性标注，评估混合检索与 Reranker 的表现，对比重排前后的指标变化
            </p>
          </div>
        </div>

        <button class="primary-button" @click="openCreateDataset">
          + 新建评估数据集
        </button>
      </header>

      <div class="page-content">
        <!-- 提示信息 -->
        <div class="intro-banner">
          <div class="intro-icon"><AppIcon name="chart-line" :size="22" /></div>
          <div>
            <h3>量化你的 RAG 检索质量</h3>
            <p>
              通过测试问题和相关性标注，评估混合检索与 Reranker
              的表现，并对比重排前后的指标变化。
            </p>
          </div>
        </div>

        <!-- 统计卡片 -->
        <div class="stats-grid">
          <div class="stat-card">
            <div class="stat-label">评估数据集</div>
            <div class="stat-value">{{ datasets.length }}</div>
            <div class="stat-desc">当前账户的数据集</div>
          </div>

          <div class="stat-card">
            <div class="stat-label">测试问题</div>
            <div class="stat-value">{{ totalQuestions }}</div>
            <div class="stat-desc">所有数据集中的问题数量</div>
          </div>

          <div class="stat-card">
            <div class="stat-label">评估次数</div>
            <div class="stat-value">{{ runs.length }}</div>
            <div class="stat-desc">当前选中数据集的历史记录</div>
          </div>

          <div class="stat-card">
            <div class="stat-label">已完成标注</div>
            <div class="stat-value">{{ labeledQuestions }}</div>
            <div class="stat-desc">当前数据集中已标注的问题</div>
          </div>
        </div>

        <!-- 数据集列表 -->
        <section class="panel">
          <div class="panel-header">
            <div>
              <h2>评估数据集</h2>
              <p>管理测试集，维护测试问题和相关性标注。</p>
            </div>

            <div class="panel-actions">
              <input
                ref="importingFile"
                type="file"
                accept=".json,application/json"
                hidden
                @change="handleImportFile"
              />

              <button
                class="secondary-button"
                :disabled="importingDataset"
                @click="triggerImport"
              >
                {{ importingDataset ? '导入中...' : '⇪ 导入数据集' }}
              </button>

              <button
                class="secondary-button"
                :disabled="loadingDatasets"
                @click="loadDatasets"
              >
                ↻ 刷新
              </button>
            </div>
          </div>

          <div v-if="loadingDatasets" class="empty-state">
            正在加载数据集...
          </div>

          <div v-else-if="datasets.length === 0" class="empty-state">
            <div class="empty-icon"><AppIcon name="folder" :size="26" /></div>
            <h3>还没有评估数据集</h3>
            <p>创建第一个数据集，开始构建 RAG 测试集。</p>
            <button class="primary-button" @click="openCreateDataset">
              创建数据集
            </button>
          </div>

          <div v-else class="dataset-list">
            <div
              v-for="dataset in datasets"
              :key="dataset.id"
              class="dataset-row"
              :class="{ selected: selectedDataset?.id === dataset.id }"
              @click="selectDataset(dataset)"
            >
              <div class="dataset-icon"><AppIcon name="folder" :size="18" /></div>

              <div class="dataset-main">
                <div class="dataset-name">{{ dataset.name }}</div>
                <div class="dataset-description">
                  {{ dataset.description || '暂无描述' }}
                </div>
                <div class="dataset-date">
                  创建于 {{ formatDate(dataset.created_at) }}
                </div>
              </div>

              <div class="dataset-count">
                <strong>{{ dataset.question_count }}</strong>
                <span>测试问题</span>
              </div>

              <div class="dataset-actions" @click.stop>
                <button
                  class="icon-button"
                  title="导出数据集为 JSON"
                  :disabled="exportingDatasetId === dataset.id"
                  @click="downloadDataset(dataset)"
                >
                  {{ exportingDatasetId === dataset.id ? '…' : '⇩' }}
                </button>

                <button
                  class="icon-button"
                  title="编辑"
                  @click="openEditDataset(dataset)"
                >
                  <AppIcon name="edit" :size="15" />
                </button>

                <button
                  class="icon-button danger"
                  title="删除"
                  @click="removeDataset(dataset)"
                >
                  <AppIcon name="trash" :size="15" />
                </button>
              </div>

              <div class="select-indicator">
                {{ selectedDataset?.id === dataset.id ? '✓' : '›' }}
              </div>
            </div>
          </div>
        </section>

        <!-- 数据集详情 -->
        <template v-if="selectedDataset">
          <section class="panel">
            <div class="panel-header">
              <div>
                <div class="section-eyebrow">DATASET DETAILS</div>
                <h2>{{ selectedDataset.name }}</h2>
                <p>
                  {{ selectedDataset.description || '暂无数据集描述' }}
                </p>
              </div>

              <button
                class="primary-button"
                @click="openCreateQuestion"
              >
                + 添加测试问题
              </button>
            </div>

            <div v-if="loadingQuestions" class="empty-state">
              正在加载测试问题...
            </div>

            <div
              v-else-if="questions.length === 0"
              class="empty-state compact"
            >
              <div class="empty-icon"><AppIcon name="file-text" :size="26" /></div>
              <h3>暂无测试问题</h3>
              <p>添加问题，然后为问题标注相关 Chunk。</p>
            </div>

            <div v-else class="question-list">
              <div
                v-for="(question, index) in questions"
                :key="question.id"
                class="question-card"
              >
                <div class="question-heading">
                  <div class="question-number">
                    Q{{ index + 1 }}
                  </div>

                  <div class="question-content">
                    <template v-if="editingQuestionId === question.id">
                      <textarea
                        v-model="editingQuestionText"
                        class="question-edit-input"
                        rows="2"
                      />

                      <div class="question-edit-actions">
                        <button
                          class="primary-button small"
                          :disabled="savingQuestionEdit"
                          @click="submitQuestionEdit(question)"
                        >
                          {{ savingQuestionEdit ? '保存中...' : '保存' }}
                        </button>

                        <button
                          class="secondary-button small"
                          :disabled="savingQuestionEdit"
                          @click="cancelEditQuestion"
                        >
                          取消
                        </button>
                      </div>
                    </template>

                    <template v-else>
                      <div class="question-text">
                        {{ question.question }}
                      </div>

                      <div class="question-meta">
                        {{ question.relevance_labels.length }} 条相关性标注
                      </div>
                    </template>
                  </div>

                  <span
                    class="status-pill"
                    :class="
                      question.relevance_labels.length
                        ? 'status-complete'
                        : 'status-pending'
                    "
                  >
                    {{
                      question.relevance_labels.length
                        ? '已完成标注'
                        : '待标注'
                    }}
                  </span>

                  <button
                    class="icon-button"
                    title="编辑问题"
                    :disabled="editingQuestionId === question.id"
                    @click="startEditQuestion(question)"
                  >
                    <AppIcon name="edit" :size="15" />
                  </button>

                  <button
                    class="icon-button danger"
                    title="删除问题"
                    @click="removeQuestion(question)"
                  >
                    <AppIcon name="trash" :size="15" />
                  </button>
                </div>

                <!-- 标注列表 -->
                <div
                  v-if="question.relevance_labels.length"
                  class="labels-area"
                >
                  <div
                    v-for="label in question.relevance_labels"
                    :key="label.id"
                    class="label-row"
                  >
                    <div class="label-main">
                      <span class="label-id">
                        {{ label.chunk_id }}
                      </span>

                      <span
                        v-if="label.document_id"
                        class="label-document"
                      >
                        Document: {{ label.document_id }}
                      </span>
                    </div>

                    <select
                      class="grade-select"
                      :class="`grade-${label.relevance_grade}`"
                      :value="label.relevance_grade"
                      :disabled="updatingLabelId === label.id"
                      title="修改相关性等级"
                      @change="onGradeChange(label, $event)"
                    >
                      <option :value="0">0 · 不相关</option>
                      <option :value="1">1 · 弱相关</option>
                      <option :value="2">2 · 相关</option>
                      <option :value="3">3 · 高度相关</option>
                    </select>

                    <button
                      class="text-danger"
                      @click="removeLabel(label)"
                    >
                      删除
                    </button>
                  </div>
                </div>

                <!-- 添加标注 -->
                <div class="add-label-area">
                  <button
                    class="text-button"
                    @click="toggleLabelForm(question.id)"
                  >
                    {{
                      labelFormQuestionId === question.id
                        ? '收起标注表单'
                        : '+ 添加相关性标注'
                    }}
                  </button>

                  <div
                    v-if="labelFormQuestionId === question.id"
                    class="label-form"
                  >
                    <div class="form-field">
                      <label>Chunk ID *</label>
                      <input
                        v-model="labelForm.chunk_id"
                        placeholder="填写知识库中的 Chunk ID"
                      />
                    </div>

                    <div class="form-field">
                      <label>Document ID</label>
                      <input
                        v-model="labelForm.document_id"
                        placeholder="可选，填写所属文档 ID"
                      />
                    </div>

                    <div class="form-field grade-field">
                      <label>相关性等级 *</label>
                      <select v-model.number="labelForm.relevance_grade">
                        <option :value="0">0 - 不相关</option>
                        <option :value="1">1 - 弱相关</option>
                        <option :value="2">2 - 相关</option>
                        <option :value="3">3 - 高度相关</option>
                      </select>
                    </div>

                    <button
                      class="primary-button small"
                      :disabled="savingLabel"
                      @click="submitLabel(question.id)"
                    >
                      {{ savingLabel ? '保存中...' : '保存标注' }}
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </section>

          <!-- 评估参数 -->
          <section class="panel">
            <div class="panel-header">
              <div>
                <div class="section-eyebrow">EVALUATION CONFIGURATION</div>
                <h2>评估配置</h2>
                <p>设置检索和重排参数，运行当前数据集。</p>
              </div>

              <span class="config-tag">RAG Pipeline</span>
            </div>

            <div class="config-grid">
              <div class="form-field">
                <label>Top K · 初始检索数量</label>
                <input
                  v-model.number="runForm.top_k"
                  type="number"
                  min="1"
                  max="50"
                />
                <small>混合检索阶段最多召回的候选数量。</small>
              </div>

              <div class="form-field">
                <label>Min Similarity · 最低相似度</label>
                <input
                  v-model.number="runForm.min_similarity"
                  type="number"
                  min="0"
                  max="1"
                  step="0.01"
                />
                <small>向量检索结果的最低相似度阈值。</small>
              </div>

              <div class="form-field">
                <label>Rerank Top N · 重排数量</label>
                <input
                  v-model.number="runForm.rerank_top_n"
                  type="number"
                  min="1"
                  max="50"
                />
                <small>Reranker 最终保留的候选数量。</small>
              </div>

              <div class="form-field">
                <label>Metric K · 指标计算范围</label>
                <input
                  v-model.number="runForm.metric_k"
                  type="number"
                  min="1"
                  max="50"
                />
                <small>计算 Precision@K、Recall@K 等指标时使用。</small>
              </div>
            </div>

            <div class="run-footer">
              <div class="run-hint">
                <span>ⓘ</span>
                所有测试问题都必须至少有一条相关性标注才能运行评估。
              </div>

              <button
                class="primary-button run-button"
                :disabled="running || !canRunEvaluation"
                @click="runEvaluation"
              >
                {{ running ? '正在执行评估...' : '▶ 开始评估' }}
              </button>
            </div>

            <div
              v-if="!canRunEvaluation"
              class="validation-hint"
            >
              {{
                questions.length === 0
                  ? '请先添加测试问题。'
                  : `还有 ${unlabeledQuestions} 道问题尚未完成标注。`
              }}
            </div>
          </section>

          <!-- 评估结果 -->
          <section class="panel">
            <div class="panel-header">
              <div>
                <div class="section-eyebrow">EVALUATION HISTORY</div>
                <h2>评估历史</h2>
                <p>查看当前数据集的历史评估记录。</p>
              </div>

              <button
                class="secondary-button"
                :disabled="loadingRuns"
                @click="loadRuns"
              >
                ↻ 刷新记录
              </button>
            </div>

            <div v-if="loadingRuns" class="empty-state">
              正在加载评估历史...
            </div>

            <div v-else-if="runs.length === 0" class="empty-state compact">
              <div class="empty-icon"><AppIcon name="chart-bar" :size="26" /></div>
              <h3>暂无评估记录</h3>
              <p>完成测试问题标注后，启动第一次评估。</p>
            </div>

            <div v-else class="run-list">
              <div
                v-for="run in runs"
                :key="run.id"
                class="run-row"
                :class="{ active: selectedRun?.id === run.id }"
                @click="selectRun(run)"
              >
                <div class="run-icon"><AppIcon name="chart-line" :size="18" /></div>

                <div class="run-info">
                  <div class="run-id">
                    {{ shortId(run.id) }}
                  </div>
                  <div class="run-date">
                    {{ formatDate(run.created_at) }}
                  </div>
                </div>

                <div class="run-question-count">
                  {{ run.question_count }} 道问题
                </div>

                <span
                  class="status-pill"
                  :class="runStatusClass(run.status)"
                >
                  {{ runStatusText(run.status) }}
                </span>

                <button
                  class="secondary-button small"
                  @click.stop="selectRun(run)"
                >
                  查看详情
                </button>
              </div>
            </div>
          </section>

          <!-- 指标对比 -->
          <section
            v-if="selectedRunDetail"
            class="panel result-panel"
          >
            <div class="panel-header">
              <div>
                <div class="section-eyebrow">METRICS COMPARISON</div>
                <h2>评估结果详情</h2>
                <p>
                  评估记录：{{ shortId(selectedRunDetail.id) }}
                </p>
              </div>

              <button
                class="secondary-button"
                @click="selectedRunDetail = null"
              >
                收起详情
              </button>
            </div>

            <div class="parameter-summary">
              <span>Top K: {{ selectedRunDetail.parameters.top_k }}</span>
              <span>
                Min Similarity:
                {{ selectedRunDetail.parameters.min_similarity }}
              </span>
              <span>
                Rerank Top N:
                {{ selectedRunDetail.parameters.rerank_top_n }}
              </span>
              <span>
                Metric K:
                {{ selectedRunDetail.parameters.metric_k }}
              </span>
            </div>

            <h3 class="subsection-title">总体指标对比</h3>

            <div
              v-if="metricEntries.length"
              class="metric-table-wrapper"
            >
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
                    v-for="metric in metricEntries"
                    :key="metric.name"
                  >
                    <td class="metric-name">
                      {{ metricLabel(metric.name) }}
                    </td>

                    <td>{{ formatMetric(metric.before) }}</td>
                    <td>{{ formatMetric(metric.after) }}</td>

                    <td
                      :class="
                        metric.delta > 0
                          ? 'positive'
                          : metric.delta < 0
                            ? 'negative'
                            : ''
                      "
                    >
                      {{ metric.delta > 0 ? '+' : '' }}
                      {{ formatMetric(metric.delta) }}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div v-else class="empty-state compact">
              当前评估记录没有可展示的指标。
            </div>

            <h3 class="subsection-title">逐题评估结果</h3>

            <div
              v-for="(item, index) in selectedRunDetail.items"
              :key="item.id"
              class="item-result"
            >
              <div class="item-result-heading">
                <strong>问题 {{ index + 1 }}</strong>
                <span>{{ shortId(item.question_id) }}</span>
              </div>

              <div class="item-metrics-grid">
                <div class="item-metric-block">
                  <div class="item-metric-title">重排前</div>
                  <div
                    v-for="(value, key) in item.retrieval_metrics"
                    :key="`before-${key}`"
                    class="item-metric-line"
                  >
                    <span>{{ metricLabel(String(key)) }}</span>
                    <strong>{{ formatMetric(value) }}</strong>
                  </div>
                </div>

                <div class="item-metric-block after-block">
                  <div class="item-metric-title">重排后</div>
                  <div
                    v-for="(value, key) in item.reranked_metrics"
                    :key="`after-${key}`"
                    class="item-metric-line"
                  >
                    <span>{{ metricLabel(String(key)) }}</span>
                    <strong>{{ formatMetric(value) }}</strong>
                  </div>
                </div>
              </div>

              <details class="result-details">
                <summary>查看检索结果明细</summary>

                <div class="result-columns">
                  <div>
                    <h4>重排前</h4>

                    <div
                      v-for="result in item.retrieved_results"
                      :key="`before-${result.chunk_id}`"
                      class="result-chunk"
                    >
                      <div class="chunk-title">
                        Rank {{ result.original_rank ?? '-' }}
                      </div>
                      <div class="chunk-id">
                        {{ result.chunk_id }}
                      </div>
                      <div class="chunk-score">
                        Similarity:
                        {{ formatNullable(result.similarity) }}
                      </div>
                    </div>
                  </div>

                  <div>
                    <h4>重排后</h4>

                    <div
                      v-for="result in item.reranked_results"
                      :key="`after-${result.chunk_id}`"
                      class="result-chunk"
                    >
                      <div class="chunk-title">
                        Rank {{ result.rerank_rank ?? '-' }}
                      </div>
                      <div class="chunk-id">
                        {{ result.chunk_id }}
                      </div>
                      <div class="chunk-score">
                        Rerank Score:
                        {{ formatNullable(result.rerank_score) }}
                      </div>
                    </div>
                  </div>
                </div>
              </details>
            </div>
          </section>
        </template>
      </div>
    </main>

    <!-- 数据集弹窗 -->
    <div
      v-if="datasetModalVisible"
      class="modal-mask"
      @click.self="datasetModalVisible = false"
    >
      <div class="modal">
        <div class="modal-header">
          <h2>
            {{ editingDataset ? '编辑评估数据集' : '新建评估数据集' }}
          </h2>
          <button
            class="close-button"
            @click="datasetModalVisible = false"
          >
            ×
          </button>
        </div>

        <div class="modal-body">
          <div class="form-field">
            <label>数据集名称 *</label>
            <input
              v-model="datasetForm.name"
              maxlength="200"
              placeholder="例如：企业知识库检索测试集"
            />
          </div>

          <div class="form-field">
            <label>描述</label>
            <textarea
              v-model="datasetForm.description"
              maxlength="5000"
              rows="4"
              placeholder="说明这个数据集的测试目标和使用场景..."
            />
          </div>
        </div>

        <div class="modal-footer">
          <button
            class="secondary-button"
            @click="datasetModalVisible = false"
          >
            取消
          </button>

          <button
            class="primary-button"
            :disabled="savingDataset"
            @click="submitDataset"
          >
            {{ savingDataset ? '保存中...' : '保存数据集' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 添加问题弹窗 -->
    <div
      v-if="questionModalVisible"
      class="modal-mask"
      @click.self="questionModalVisible = false"
    >
      <div class="modal">
        <div class="modal-header">
          <h2>添加测试问题</h2>
          <button
            class="close-button"
            @click="questionModalVisible = false"
          >
            ×
          </button>
        </div>

        <div class="modal-body">
          <div class="form-field">
            <label>测试问题 *</label>
            <textarea
              v-model="questionForm.question"
              rows="5"
              maxlength="10000"
              placeholder="输入一个真实用户可能提出的问题..."
            />
            <small>
              建议使用真实业务场景中的问题，便于评估实际检索质量。
            </small>
          </div>
        </div>

        <div class="modal-footer">
          <button
            class="secondary-button"
            @click="questionModalVisible = false"
          >
            取消
          </button>

          <button
            class="primary-button"
            :disabled="savingQuestion"
            @click="submitQuestion"
          >
            {{ savingQuestion ? '保存中...' : '添加问题' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 全局消息 -->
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
  onDeactivated,
  onMounted,
  reactive,
  ref,
} from 'vue'
import {
  evaluationHasUnread,
  evaluationRunning,
} from '../stores/uiState'

defineOptions({ name: 'EvaluationView' })

import {
  createEvaluationDataset,
  getEvaluationDatasets,
  updateEvaluationDataset,
  deleteEvaluationDataset,
  createEvaluationQuestion,
  updateEvaluationQuestion,
  getEvaluationQuestions,
  deleteEvaluationQuestion,
  createRelevanceLabel,
  updateRelevanceLabel,
  deleteRelevanceLabel,
  executeEvaluation,
  getEvaluationRuns,
  getEvaluationRunDetail,
  exportEvaluationDataset,
  importEvaluationDataset,
} from '../api/evaluation'

import type {
  EvaluationDataset,
  EvaluationQuestion,
  EvaluationLabel,
  EvaluationRun,
  EvaluationRunDetail,
} from '../api/evaluation'

// 页面状态
const loadingDatasets = ref(false)
const loadingQuestions = ref(false)
const loadingRuns = ref(false)
const savingDataset = ref(false)
const savingQuestion = ref(false)
const savingLabel = ref(false)
const running = ref(false)

const datasets = ref<EvaluationDataset[]>([])
const questions = ref<EvaluationQuestion[]>([])
const runs = ref<EvaluationRun[]>([])

const selectedDataset = ref<EvaluationDataset | null>(null)
const selectedRun = ref<EvaluationRun | null>(null)
const selectedRunDetail = ref<EvaluationRunDetail | null>(null)

// 弹窗
const datasetModalVisible = ref(false)
const questionModalVisible = ref(false)
const editingDataset = ref(false)

const labelFormQuestionId = ref<string | null>(null)

// 表单
const datasetForm = reactive({
  name: '',
  description: '',
})

const questionForm = reactive({
  question: '',
})

const labelForm = reactive({
  chunk_id: '',
  document_id: '',
  relevance_grade: 2,
})

const runForm = reactive({
  top_k: 10,
  min_similarity: 0.35,
  rerank_top_n: 5,
  metric_k: 5,
})

// 数据集导入 / 导出
const importingDataset = ref(false)
const importingFile = ref<HTMLInputElement | null>(null)
const exportingDatasetId = ref<string | null>(null)

// 问题编辑
const editingQuestionId = ref<string | null>(null)
const editingQuestionText = ref('')
const savingQuestionEdit = ref(false)

// 标注等级修改
const updatingLabelId = ref<string | null>(null)

// 当前正在编辑的数据集 ID
const editingDatasetId = ref<string | null>(null)

// 消息
const toast = reactive({
  message: '',
  type: 'success',
})

let toastTimer: ReturnType<typeof setTimeout> | null = null

function notify(message: string, type = 'success') {
  toast.message = message
  toast.type = type

  if (toastTimer) {
    clearTimeout(toastTimer)
  }

  toastTimer = setTimeout(() => {
    toast.message = ''
  }, 3000)
}

// 统计
const totalQuestions = computed(() => {
  return datasets.value.reduce(
    (total, dataset) => total + dataset.question_count,
    0,
  )
})

const labeledQuestions = computed(() => {
  return questions.value.filter(
    question => question.relevance_labels.length > 0,
  ).length
})

const unlabeledQuestions = computed(() => {
  return questions.value.filter(
    question => question.relevance_labels.length === 0,
  ).length
})

const canRunEvaluation = computed(() => {
  return (
    questions.value.length > 0 &&
    unlabeledQuestions.value === 0 &&
    !running.value
  )
})

// 指标对比
const metricEntries = computed(() => {
  const before =
    selectedRunDetail.value?.summary?.retrieval || {}

  const after =
    selectedRunDetail.value?.summary?.reranked || {}

  const keys = Array.from(
    new Set([...Object.keys(before), ...Object.keys(after)]),
  )

  return keys.map(name => {
    const beforeValue = Number(before[name] ?? 0)
    const afterValue = Number(after[name] ?? 0)

    return {
      name,
      before: beforeValue,
      after: afterValue,
      delta: afterValue - beforeValue,
    }
  })
})

// 加载数据集
async function loadDatasets() {
  loadingDatasets.value = true

  try {
    const response = await getEvaluationDatasets({
      limit: 100,
      offset: 0,
    }) as unknown as EvaluationDataset[]

    datasets.value = Array.isArray(response) ? response : []

    if (selectedDataset.value) {
      const updated = datasets.value.find(
        item => item.id === selectedDataset.value?.id,
      )

      if (updated) {
        selectedDataset.value = updated
      } else {
        selectedDataset.value = null
        questions.value = []
        runs.value = []
        selectedRunDetail.value = null
      }
    }
  } catch (error) {
    notify(getErrorMessage(error), 'error')
  } finally {
    loadingDatasets.value = false
  }
}

// 选择数据集
async function selectDataset(dataset: EvaluationDataset) {
  selectedDataset.value = dataset
  selectedRun.value = null
  selectedRunDetail.value = null
  labelFormQuestionId.value = null

  await Promise.all([
    loadQuestions(),
    loadRuns(),
  ])
}

// 加载问题
async function loadQuestions() {
  if (!selectedDataset.value) return

  loadingQuestions.value = true

  try {
    const response = await getEvaluationQuestions(
      selectedDataset.value.id,
    ) as unknown as EvaluationQuestion[]

    questions.value = Array.isArray(response) ? response : []
  } catch (error) {
    notify(getErrorMessage(error), 'error')
  } finally {
    loadingQuestions.value = false
  }
}

// 加载评估历史
async function loadRuns() {
  if (!selectedDataset.value) return

  loadingRuns.value = true

  try {
    const response = await getEvaluationRuns(
      selectedDataset.value.id,
    ) as unknown as EvaluationRun[]

    runs.value = Array.isArray(response) ? response : []
  } catch (error) {
    notify(getErrorMessage(error), 'error')
  } finally {
    loadingRuns.value = false
  }
}

// 创建数据集
function openCreateDataset() {
  editingDataset.value = false
  editingDatasetId.value = null

  datasetForm.name = ''
  datasetForm.description = ''

  datasetModalVisible.value = true
}

// 编辑数据集
function openEditDataset(dataset: EvaluationDataset) {
  editingDataset.value = true
  editingDatasetId.value = dataset.id

  datasetForm.name = dataset.name
  datasetForm.description = dataset.description || ''

  datasetModalVisible.value = true
}

// 提交数据集
async function submitDataset() {
  if (!datasetForm.name.trim()) {
    notify('请输入数据集名称。', 'error')
    return
  }

  savingDataset.value = true

  try {
    const data = {
      name: datasetForm.name.trim(),
      description: datasetForm.description.trim() || null,
    }

    if (editingDataset.value && editingDatasetId.value) {
      await updateEvaluationDataset(
        editingDatasetId.value,
        data,
      )
      notify('数据集更新成功。')
    } else {
      await createEvaluationDataset(data)
      notify('数据集创建成功。')
    }

    datasetModalVisible.value = false

    await loadDatasets()

    if (editingDataset.value && selectedDataset.value) {
      const updated = datasets.value.find(
        item => item.id === editingDatasetId.value,
      )

      if (updated) {
        selectedDataset.value = updated
      }
    }
  } catch (error) {
    notify(getErrorMessage(error), 'error')
  } finally {
    savingDataset.value = false
  }
}

// 删除数据集
async function removeDataset(dataset: EvaluationDataset) {
  const confirmed = window.confirm(
    `确定删除评估数据集「${dataset.name}」吗？\n\n该操作会删除此数据集下的问题、标注和关联评估记录，无法撤销。`,
  )

  if (!confirmed) return

  try {
    await deleteEvaluationDataset(dataset.id)
  } catch (error) {
    // 后端在存在历史运行记录时返回 409，需要二次确认后强制删除
    if (!isRunConflict(error)) {
      notify(getErrorMessage(error), 'error')
      return
    }

    const forced = window.confirm(
      `${getErrorMessage(error)}\n\n是否连同历史评估记录一起删除？`,
    )

    if (!forced) return

    try {
      await deleteEvaluationDataset(dataset.id, true)
    } catch (forceError) {
      notify(getErrorMessage(forceError), 'error')
      return
    }
  }

  if (selectedDataset.value?.id === dataset.id) {
    selectedDataset.value = null
    questions.value = []
    runs.value = []
    selectedRunDetail.value = null
  }

  await loadDatasets()
  notify('数据集已删除。')
}

function isRunConflict(error: unknown): boolean {
  const status =
    (error as { status?: number })?.status ??
    (error as { response?: { status?: number } })?.response?.status

  return status === 409
}

// 导出数据集
async function downloadDataset(dataset: EvaluationDataset) {
  exportingDatasetId.value = dataset.id

  try {
    const payload = await exportEvaluationDataset(dataset.id)

    downloadTextFile(
      `${safeFileName(dataset.name)}.json`,
      JSON.stringify(payload, null, 2),
      'application/json',
    )

    notify('数据集已导出。')
  } catch (error) {
    notify(getErrorMessage(error), 'error')
  } finally {
    exportingDatasetId.value = null
  }
}

// 触发导入文件选择
function triggerImport() {
  importingFile.value?.click()
}

async function handleImportFile(event: Event) {
  const target = event.target as HTMLInputElement
  const file = target.files?.[0]

  if (!file) return

  importingDataset.value = true

  try {
    const text = await file.text()
    let parsed: unknown

    try {
      parsed = JSON.parse(text)
    } catch {
      notify('导入失败：文件不是合法的 JSON。', 'error')
      return
    }

    const payload = normalizeImportPayload(parsed)
    const result = await importEvaluationDataset(payload)

    const warningText = result.warnings?.length
      ? `\n提示：${result.warnings.join('；')}`
      : ''

    notify(
      `导入成功：${result.question_count} 个问题、${result.label_count} 条标注。${warningText}`,
    )

    await loadDatasets()
  } catch (error) {
    notify(getErrorMessage(error), 'error')
  } finally {
    importingDataset.value = false

    if (importingFile.value) {
      importingFile.value.value = ''
    }
  }
}

/**
 * 校验并归一化导入内容，尽量给出明确错误位置。
 */
function normalizeImportPayload(raw: unknown) {
  if (typeof raw !== 'object' || raw === null) {
    throw new Error('导入文件格式错误：顶层必须是 JSON 对象。')
  }

  const data = raw as Record<string, unknown>
  const name = typeof data.name === 'string' ? data.name.trim() : ''

  if (!name) {
    throw new Error('导入文件缺少 name 字段。')
  }

  const questions = data.questions

  if (!Array.isArray(questions) || questions.length === 0) {
    throw new Error('导入文件缺少 questions 数组，或数组为空。')
  }

  const normalized = questions.map((item, index) => {
    if (typeof item !== 'object' || item === null) {
      throw new Error(`第 ${index + 1} 个问题格式错误：必须是对象。`)
    }

    const entry = item as Record<string, unknown>
    const text =
      typeof entry.question === 'string' ? entry.question.trim() : ''

    if (!text) {
      throw new Error(`第 ${index + 1} 个问题缺少 question 文本。`)
    }

    const rawLabels = entry.labels

    if (rawLabels !== undefined && !Array.isArray(rawLabels)) {
      throw new Error(`第 ${index + 1} 个问题的 labels 必须是数组。`)
    }

    const labels = (rawLabels || []).map((label, labelIndex) => {
      if (typeof label !== 'object' || label === null) {
        throw new Error(
          `第 ${index + 1} 个问题的第 ${labelIndex + 1} 条标注格式错误。`,
        )
      }

      const record = label as Record<string, unknown>
      const chunkId =
        typeof record.chunk_id === 'string' ? record.chunk_id.trim() : ''

      if (!chunkId) {
        throw new Error(
          `第 ${index + 1} 个问题的第 ${labelIndex + 1} 条标注缺少 chunk_id。`,
        )
      }

      const grade = Number(record.relevance_grade)

      if (!Number.isInteger(grade) || grade < 0 || grade > 3) {
        throw new Error(
          `第 ${index + 1} 个问题的第 ${labelIndex + 1} 条标注相关性等级必须是 0-3 的整数。`,
        )
      }

      return {
        chunk_id: chunkId,
        document_id:
          typeof record.document_id === 'string'
            ? record.document_id
            : null,
        relevance_grade: grade,
      }
    })

    return { question: text, labels }
  })

  return {
    name,
    description:
      typeof data.description === 'string' ? data.description : null,
    questions: normalized,
  }
}

function safeFileName(name: string): string {
  return (name || 'dataset').replace(/[\\/:*?"<>|]/g, '_').slice(0, 60)
}

function downloadTextFile(
  filename: string,
  content: string,
  mime: string,
) {
  const blob = new Blob([content], { type: `${mime};charset=utf-8` })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')

  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()

  link.remove()
  URL.revokeObjectURL(url)
}

// 添加测试问题
function openCreateQuestion() {
  questionForm.question = ''
  questionModalVisible.value = true
}

async function submitQuestion() {
  if (!selectedDataset.value) return

  if (!questionForm.question.trim()) {
    notify('请输入测试问题。', 'error')
    return
  }

  savingQuestion.value = true

  try {
    await createEvaluationQuestion(
      selectedDataset.value.id,
      {
        question: questionForm.question.trim(),
      },
    )

    questionModalVisible.value = false

    await loadQuestions()
    await loadDatasets()

    notify('测试问题添加成功。')
  } catch (error) {
    notify(getErrorMessage(error), 'error')
  } finally {
    savingQuestion.value = false
  }
}

// 删除问题
async function removeQuestion(question: EvaluationQuestion) {
  const confirmed = window.confirm(
    '确定删除这道测试问题及其相关性标注吗？',
  )

  if (!confirmed) return

  try {
    await deleteEvaluationQuestion(question.id)

    await loadQuestions()
    await loadDatasets()

    notify('测试问题已删除。')
  } catch (error) {
    notify(getErrorMessage(error), 'error')
  }
}

// 编辑测试问题
function startEditQuestion(question: EvaluationQuestion) {
  editingQuestionId.value = question.id
  editingQuestionText.value = question.question
}

function cancelEditQuestion() {
  editingQuestionId.value = null
  editingQuestionText.value = ''
}

async function submitQuestionEdit(question: EvaluationQuestion) {
  const text = editingQuestionText.value.trim()

  if (!text) {
    notify('问题内容不能为空。', 'error')
    return
  }

  if (text === question.question) {
    cancelEditQuestion()
    return
  }

  savingQuestionEdit.value = true

  try {
    await updateEvaluationQuestion(question.id, text)
    await loadQuestions()

    cancelEditQuestion()
    notify('问题已更新。')
  } catch (error) {
    notify(getErrorMessage(error), 'error')
  } finally {
    savingQuestionEdit.value = false
  }
}

// 修改标注等级
async function changeLabelGrade(
  label: EvaluationLabel,
  grade: number,
) {
  const nextGrade = Number(grade)

  if (nextGrade === label.relevance_grade) return

  updatingLabelId.value = label.id

  try {
    await updateRelevanceLabel(label.id, nextGrade)
    await loadQuestions()

    notify('标注等级已更新。')
  } catch (error) {
    notify(getErrorMessage(error), 'error')
  } finally {
    updatingLabelId.value = null
  }
}

function onGradeChange(label: EvaluationLabel, event: Event) {
  const value = Number((event.target as HTMLSelectElement).value)

  changeLabelGrade(label, value)
}

// 展开标注表单
function toggleLabelForm(questionId: string) {
  if (labelFormQuestionId.value === questionId) {
    labelFormQuestionId.value = null
    return
  }

  labelFormQuestionId.value = questionId

  labelForm.chunk_id = ''
  labelForm.document_id = ''
  labelForm.relevance_grade = 2
}

// 提交相关性标注
async function submitLabel(questionId: string) {
  if (!labelForm.chunk_id.trim()) {
    notify('Chunk ID 不能为空。', 'error')
    return
  }

  if (
    !Number.isInteger(labelForm.relevance_grade) ||
    labelForm.relevance_grade < 0 ||
    labelForm.relevance_grade > 3
  ) {
    notify('相关性等级必须为 0 到 3。', 'error')
    return
  }

  savingLabel.value = true

  try {
    await createRelevanceLabel(questionId, {
      chunk_id: labelForm.chunk_id.trim(),
      document_id: labelForm.document_id.trim() || null,
      relevance_grade: labelForm.relevance_grade,
    })

    await loadQuestions()

    labelFormQuestionId.value = null

    notify('相关性标注添加成功。')
  } catch (error) {
    notify(getErrorMessage(error), 'error')
  } finally {
    savingLabel.value = false
  }
}

// 删除标注
async function removeLabel(label: EvaluationLabel) {
  const confirmed = window.confirm(
    `确定删除 Chunk ${label.chunk_id} 的相关性标注吗？`,
  )

  if (!confirmed) return

  try {
    await deleteRelevanceLabel(label.id)
    await loadQuestions()

    notify('相关性标注已删除。')
  } catch (error) {
    notify(getErrorMessage(error), 'error')
  }
}

// 执行评估
async function runEvaluation() {
  if (!selectedDataset.value) return

  if (!canRunEvaluation.value) {
    notify('请先完成所有测试问题的相关性标注。', 'error')
    return
  }

  const { top_k, min_similarity, rerank_top_n, metric_k } =
    runForm

  if (
    !Number.isInteger(top_k) ||
    top_k < 1 ||
    top_k > 50
  ) {
    notify('Top K 必须为 1 到 50 的整数。', 'error')
    return
  }

  if (
    !Number.isFinite(min_similarity) ||
    min_similarity < 0 ||
    min_similarity > 1
  ) {
    notify('最低相似度必须在 0 到 1 之间。', 'error')
    return
  }

  if (
    !Number.isInteger(rerank_top_n) ||
    rerank_top_n < 1 ||
    rerank_top_n > 50
  ) {
    notify('Rerank Top N 必须为 1 到 50 的整数。', 'error')
    return
  }

  if (
    !Number.isInteger(metric_k) ||
    metric_k < 1 ||
    metric_k > 50
  ) {
    notify('Metric K 必须为 1 到 50 的整数。', 'error')
    return
  }

  const confirmed = window.confirm(
    `即将对「${selectedDataset.value.name}」执行评估。\n\n测试问题：${questions.value.length} 道\nTop K：${top_k}\nRerank Top N：${rerank_top_n}\nMetric K：${metric_k}\n\n确认执行？`,
  )

  if (!confirmed) return

  const targetDatasetId = selectedDataset.value.id

  running.value = true
  evaluationRunning.value = true
  evaluationHasUnread.value = false

  try {
    const result = await executeEvaluation(
      targetDatasetId,
      {
        top_k,
        min_similarity,
        rerank_top_n,
        metric_k,
      },
    ) as unknown as EvaluationRun

    if (!isUnmounted) {
      if (isViewActive) {
        notify('评估执行完成。')
      } else {
        evaluationHasUnread.value = true
      }

      if (selectedDataset.value?.id === targetDatasetId) {
        await loadRuns()

        if (result?.id) {
          await selectRun(result)
        }
      }
    }
  } catch (error) {
    if (!isUnmounted) {
      if (isViewActive) {
        notify(getErrorMessage(error), 'error')
      } else {
        evaluationHasUnread.value = true
      }

      // 后端失败时会落库 failed 状态记录，刷新列表便于追踪
      if (selectedDataset.value?.id === targetDatasetId) {
        try {
          await loadRuns()
        } catch {
          // 忽略二次刷新错误，保留原始失败提示
        }
      }
    }
  } finally {
    running.value = false
    evaluationRunning.value = false
  }
}

// 查看评估详情
async function selectRun(run: EvaluationRun) {
  selectedRun.value = run
  selectedRunDetail.value = null

  try {
    const response = await getEvaluationRunDetail(
      run.id,
    ) as unknown as EvaluationRunDetail

    selectedRunDetail.value = response
  } catch (error) {
    notify(getErrorMessage(error), 'error')
  }
}

// 指标中文名称（仅覆盖后端实际计算的指标）
function metricLabel(name: string) {
  const labels: Record<string, string> = {
    precision: 'Precision',
    recall: 'Recall',
    mrr: 'MRR',
    ndcg: 'NDCG',
  }

  // 后端返回形如 precision@5、recall@5、mrr@5、ndcg@5
  const [base, suffix] = name.toLowerCase().split('@')

  const display = labels[base]

  if (!display) return name

  return suffix ? `${display}@${suffix}` : display
}

// 数值格式化
function formatMetric(value: number | null | undefined) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) {
    return '-'
  }

  return Number(value).toFixed(4)
}

function formatNullable(value: number | null | undefined) {
  return value === null || value === undefined
    ? '-'
    : Number(value).toFixed(4)
}

// 日期格式化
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

// 错误信息
function getErrorMessage(error: unknown) {
  if (error instanceof Error) {
    return error.message
  }

  return '操作失败，请稍后重试。'
}

function runStatusText(status?: string) {
  if (status === 'completed') return '已完成'
  if (status === 'running') return '执行中'
  if (status === 'failed') return '失败'
  return status || '-'
}

function runStatusClass(status?: string) {
  if (status === 'completed') return 'status-complete'
  if (status === 'failed') return 'status-failed'
  return 'status-pending'
}

let isViewActive = false
let isUnmounted = false

// 初始化
onMounted(async () => {
  isUnmounted = false
  isViewActive = true
  evaluationHasUnread.value = false
  await loadDatasets()
})

onActivated(() => {
  isViewActive = true
  evaluationHasUnread.value = false
})

onDeactivated(() => {
  isViewActive = false
})

onBeforeUnmount(() => {
  isUnmounted = true
  isViewActive = false
  evaluationRunning.value = false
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

.evaluation-layout {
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

.primary-button:disabled,
.secondary-button:disabled {
  opacity: 0.5;
  box-shadow: var(--clay-shadow-badge);
  cursor: not-allowed;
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

.primary-button.small,
.secondary-button.small {
  padding: 8px 16px;
  font-size: 13px;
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
  background: var(--clay-card-lavender-bg);
}

.stat-card:nth-child(3) {
  background: var(--clay-card-mint-bg);
}

.stat-card:nth-child(4) {
  background: var(--clay-card-sky-bg);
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
  font-size: 32px;
  font-weight: 800;
  color: var(--color-amber-strong);
  margin-top: 10px;
  line-height: 1.15;
}

.stat-desc {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--color-text-muted);
  margin-top: 6px;
}

/* Panels */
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

.panel-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
}

.question-edit-input {
  width: 100%;
  padding: 13px 16px;
  border: 0;
  border-radius: var(--radius-inputs);
  background: var(--clay-input-bg);
  color: var(--color-text-strong);
  font-size: 14px;
  font-weight: 600;
  line-height: 1.7;
  resize: vertical;
  box-sizing: border-box;
  box-shadow: var(--clay-shadow-input);
}

.question-edit-input:focus {
  outline: none;
  background: #ffffff;
  box-shadow: var(--clay-shadow-input-focus);
}

.question-edit-actions {
  display: flex;
  gap: 10px;
  margin-top: 12px;
}

.grade-select {
  padding: 7px 14px;
  border: 0;
  border-radius: var(--radius-full);
  font-size: 12.5px;
  font-weight: 800;
  cursor: pointer;
  appearance: none;
  text-align: center;
  box-shadow: var(--clay-shadow-badge);
}

.grade-select:disabled {
  cursor: wait;
  opacity: 0.7;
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

.config-tag {
  background: var(--color-lavender);
  color: var(--color-lavender-ink);
  border-radius: var(--radius-full);
  padding: 7px 16px;
  font-size: 12.5px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

/* Dataset */
.dataset-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.dataset-row {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 18px 20px;
  border: 0;
  border-radius: 24px;
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
  cursor: pointer;
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring),
    background 260ms ease;
}

.dataset-row:hover {
  transform: translateY(-3px);
  box-shadow: var(--clay-shadow-soft-hover);
}

.dataset-row.selected {
  background: var(--clay-card-pink-bg);
  box-shadow:
    8px 8px 18px rgba(248, 180, 217, 0.42),
    -6px -6px 14px rgba(255, 255, 255, 0.85),
    inset 4px 4px 8px rgba(255, 255, 255, 0.65),
    inset -4px -4px 8px rgba(219, 112, 147, 0.14);
}

.dataset-row.selected .dataset-name {
  color: var(--color-amber-strong);
}

.dataset-icon {
  width: 44px;
  height: 44px;
  flex-shrink: 0;
}

.dataset-main {
  flex: 1;
  min-width: 0;
}

.dataset-name {
  font-size: 16px;
  font-weight: 800;
  color: var(--color-text-strong);
}

.dataset-description {
  margin-top: 4px;
  color: var(--color-text-muted);
  font-size: 13.5px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
}

.dataset-date {
  margin-top: 6px;
  color: var(--color-text-subtle);
  font-size: 12px;
  font-weight: 600;
}

.dataset-count {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 84px;
  padding: 8px 14px;
  border-radius: 18px;
  background: var(--clay-input-bg);
  box-shadow: var(--clay-shadow-input);
}

.dataset-count strong {
  font-size: 20px;
  font-weight: 800;
  color: var(--color-amber-strong);
}

.dataset-count span {
  margin-top: 2px;
  font-size: 11.5px;
  font-weight: 700;
  color: var(--color-text-subtle);
}

.dataset-actions {
  display: flex;
  gap: 8px;
}

.icon-button {
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
  border: 0;
  background: var(--clay-btn-cream-bg);
  color: var(--color-text-strong);
  border-radius: 14px;
  cursor: pointer;
  box-shadow: var(--clay-shadow-soft);
}

.icon-button:hover {
  background: var(--clay-card-sky-bg);
  color: var(--color-sky-ink);
  transform: translateY(-2px);
}

.icon-button.danger:hover {
  background: var(--clay-card-peach-bg);
  color: var(--color-peach-ink);
}

.select-indicator {
  width: 28px;
  height: 28px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: var(--color-sky);
  color: var(--color-sky-ink);
  font-size: 16px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

/* Questions */
.question-list {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.question-card {
  border: 0;
  border-radius: 26px;
  padding: 22px 24px;
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring);
}

.question-card:hover {
  transform: translateY(-2px);
  box-shadow: var(--clay-shadow-soft-hover);
}

.question-heading {
  display: flex;
  align-items: flex-start;
  gap: 14px;
}

.question-number {
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 16px;
  background: var(--color-lavender);
  color: var(--color-lavender-ink);
  font-size: 13px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

.question-content {
  flex: 1;
  min-width: 0;
}

.question-text {
  font-size: 15px;
  font-weight: 800;
  color: var(--color-text-strong);
  line-height: 1.7;
  overflow-wrap: anywhere;
}

.question-meta {
  color: var(--color-text-subtle);
  font-size: 12.5px;
  font-weight: 600;
  margin-top: 6px;
}

.status-pill {
  padding: 6px 14px;
  border-radius: var(--radius-full);
  font-size: 12px;
  font-weight: 800;
  white-space: nowrap;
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

.labels-area {
  margin: 16px 0 0 54px;
  padding: 12px 16px;
  background: var(--clay-input-bg);
  border-radius: 20px;
  box-shadow: var(--clay-shadow-input);
}

.label-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px dashed rgba(124, 63, 88, 0.14);
}

.label-row:last-child {
  border-bottom: 0;
}

.label-main {
  flex: 1;
  min-width: 0;
}

.label-id {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: var(--color-text-strong);
  font-family: var(--font-mono);
  overflow-wrap: anywhere;
}

.label-document {
  display: block;
  margin-top: 4px;
  color: var(--color-text-subtle);
  font-size: 11.5px;
  font-weight: 600;
  overflow-wrap: anywhere;
}

.grade-0 {
  background: var(--color-peach);
  color: var(--color-peach-ink);
}

.grade-1 {
  background: var(--color-lemon);
  color: var(--color-lemon-ink);
}

.grade-2 {
  background: var(--color-sky);
  color: var(--color-sky-ink);
}

.grade-3 {
  background: var(--color-mint);
  color: var(--color-mint-ink);
}

.text-danger {
  padding: 6px 12px;
  border: 0;
  border-radius: var(--radius-full);
  background: var(--clay-card-peach-bg);
  color: var(--color-peach-ink);
  font-size: 12px;
  font-weight: 800;
  cursor: pointer;
  box-shadow: var(--clay-shadow-badge);
}

.add-label-area {
  margin: 14px 0 0 54px;
}

.text-button {
  padding: 8px 16px;
  border: 0;
  border-radius: var(--radius-buttons);
  background: var(--clay-card-sky-bg);
  color: var(--color-sky-ink);
  font-size: 13px;
  font-weight: 800;
  cursor: pointer;
  box-shadow: var(--clay-shadow-soft);
}

.text-button:hover {
  transform: translateY(-2px);
}

.label-form {
  display: grid;
  grid-template-columns: 1.5fr 1.5fr 1fr auto;
  align-items: end;
  gap: 14px;
  padding: 18px;
  margin-top: 14px;
  background: var(--clay-card-bg);
  border: 0;
  border-radius: 22px;
  box-shadow: var(--clay-shadow-soft);
}

/* Form */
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

.form-field input,
.form-field select,
.form-field textarea {
  width: 100%;
  min-width: 0;
  padding: 12px 16px;
  border: 0;
  border-radius: var(--radius-inputs);
  background: var(--clay-input-bg);
  color: var(--color-text-strong);
  font-size: 14px;
  font-weight: 600;
  outline: none;
  font-family: inherit;
  box-shadow: var(--clay-shadow-input);
  transition:
    box-shadow 300ms var(--clay-spring),
    background 260ms ease;
}

.form-field input:focus,
.form-field select:focus,
.form-field textarea:focus {
  background: #ffffff;
  box-shadow: var(--clay-shadow-input-focus);
}

.form-field small {
  color: var(--color-text-subtle);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.6;
}

.config-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 20px;
}

.run-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  margin-top: 26px;
  padding-top: 20px;
  border-top: 2px dashed rgba(124, 63, 88, 0.12);
}

.run-hint {
  color: var(--color-text-muted);
  font-size: 13px;
  font-weight: 600;
  line-height: 1.6;
}

.run-button {
  min-width: 164px;
  padding: 14px 28px;
  font-size: 16px;
}

.validation-hint {
  margin-top: 14px;
  padding: 10px 16px;
  border-radius: 18px;
  background: var(--clay-card-lemon-bg);
  color: var(--color-lemon-ink);
  font-size: 13px;
  font-weight: 700;
  text-align: right;
  box-shadow: var(--clay-shadow-badge);
}

/* Run history */
.run-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.run-row {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 16px 20px;
  border: 0;
  border-radius: 24px;
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
  cursor: pointer;
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring),
    background 260ms ease;
}

.run-row:hover {
  transform: translateY(-2px);
  box-shadow: var(--clay-shadow-soft-hover);
}

.run-row.active {
  background: var(--clay-card-lavender-bg);
}

.run-icon {
  width: 42px;
  height: 42px;
  flex-shrink: 0;
}

.run-info {
  flex: 1;
  min-width: 0;
}

.run-id {
  font-size: 15px;
  font-weight: 800;
  color: var(--color-text-strong);
  font-family: var(--font-mono);
}

.run-date {
  margin-top: 4px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--color-text-subtle);
}

.run-question-count {
  color: var(--color-text-muted);
  font-size: 13.5px;
  font-weight: 700;
}

/* Results */
.parameter-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  padding: 14px 18px;
  background: var(--clay-input-bg);
  border-radius: 20px;
  box-shadow: var(--clay-shadow-input);
}

.parameter-summary span {
  padding: 5px 12px;
  border-radius: var(--radius-full);
  background: var(--clay-card-white-bg);
  color: var(--color-text-strong);
  font-size: 12.5px;
  font-weight: 700;
  box-shadow: var(--clay-shadow-badge);
}

.subsection-title {
  margin: 26px 0 14px;
  font-size: 17px;
  font-weight: 800;
  color: var(--color-amber-strong);
}

.metric-table-wrapper {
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
  font-size: 14px;
}

.metric-table th,
.metric-table td {
  padding: 13px 16px;
  text-align: left;
}

.metric-table th {
  color: var(--color-text-muted);
  font-size: 12.5px;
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

.item-result {
  border: 0;
  border-radius: 26px;
  padding: 20px 22px;
  margin-bottom: 16px;
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
}

.item-result-heading {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  font-size: 14px;
  color: var(--color-text-strong);
}

.item-result-heading span {
  color: var(--color-text-subtle);
  font-family: var(--font-mono);
}

.item-metrics-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-top: 14px;
}

.item-metric-block {
  padding: 16px 18px;
  background: var(--clay-card-bg);
  border-radius: 20px;
  box-shadow: var(--clay-shadow-badge);
}

.after-block {
  background: var(--clay-card-mint-bg);
}

.item-metric-title {
  font-size: 13.5px;
  font-weight: 800;
  color: var(--color-amber-strong);
  margin-bottom: 10px;
}

.item-metric-line {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  padding: 6px 0;
  color: var(--color-text-muted);
  font-size: 13px;
  font-weight: 600;
}

.item-metric-line strong {
  color: var(--color-text-strong);
  font-weight: 800;
}

.result-details {
  margin-top: 16px;
  padding-top: 14px;
  border-top: 2px dashed rgba(124, 63, 88, 0.12);
}

.result-details summary {
  color: var(--color-sky-ink);
  font-size: 13.5px;
  font-weight: 800;
  cursor: pointer;
}

.result-columns {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-top: 14px;
}

.result-columns h4 {
  font-size: 14px;
  margin-bottom: 10px;
}

.result-chunk {
  border: 0;
  border-radius: 18px;
  padding: 12px 14px;
  margin-bottom: 10px;
  background: var(--clay-input-bg);
  box-shadow: var(--clay-shadow-input);
}

.chunk-title {
  color: var(--color-lavender-ink);
  font-size: 12.5px;
  font-weight: 800;
}

.chunk-id {
  margin-top: 6px;
  font-size: 12px;
  font-family: var(--font-mono);
  color: var(--color-text-strong);
  overflow-wrap: anywhere;
}

.chunk-score {
  margin-top: 6px;
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 600;
}

/* Empty */
.empty-state {
  text-align: center;
  padding: 44px 20px;
  color: var(--color-text-muted);
  font-size: 14px;
  font-weight: 600;
}

.empty-state.compact {
  padding: 30px 20px;
}

.empty-state h3 {
  color: var(--color-amber-strong);
  font-size: 18px;
  margin: 10px 0 8px;
}

.empty-state p {
  font-size: 13.5px;
  margin: 0 0 18px;
}

/* Modal */
.modal-mask {
  position: fixed;
  inset: 0;
  z-index: 100;
  background: rgba(124, 63, 88, 0.28);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  display: grid;
  place-items: center;
  padding: 20px;
  animation: fade-in 220ms ease;
}

.modal {
  width: 100%;
  max-width: 520px;
  background: var(--clay-card-bg);
  border-radius: 36px;
  overflow: hidden;
  box-shadow: var(--clay-shadow-modal);
  animation: clay-pop 340ms var(--clay-spring);
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 24px 28px 16px;
}

.modal-header h2 {
  margin: 0;
  font-size: 20px;
  font-weight: 800;
  color: var(--color-amber-strong);
}

.close-button {
  width: 36px;
  height: 36px;
  border: 0;
  border-radius: 14px;
  background: var(--clay-btn-cream-bg);
  color: var(--color-text-strong);
  font-size: 22px;
  font-weight: 800;
  cursor: pointer;
  box-shadow: var(--clay-shadow-soft);
}

.close-button:hover {
  background: var(--clay-card-peach-bg);
  color: var(--color-peach-ink);
}

.modal-body {
  display: flex;
  flex-direction: column;
  gap: 20px;
  padding: 8px 28px 24px;
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  padding: 16px 28px 24px;
}

/* Toast */
.toast {
  position: fixed;
  right: 28px;
  bottom: 28px;
  z-index: 200;
  padding: 15px 24px;
  border-radius: var(--radius-buttons);
  background: var(--clay-card-lavender-bg);
  color: var(--color-lavender-ink);
  font-size: 14px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-modal);
  max-width: min(420px, calc(100vw - 40px));
  animation: clay-pop 300ms var(--clay-spring);
}

.toast.success {
  background: var(--clay-btn-mint-bg);
  color: var(--color-mint-ink);
}

.toast.error {
  background: var(--clay-btn-danger-bg);
  color: #ffffff;
}

/* Responsive */
@media (max-width: 1100px) {
  .stats-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
  }

  .config-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .label-form {
    grid-template-columns: 1fr 1fr;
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

  .panel-header {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .dataset-row {
    gap: 10px;
    flex-wrap: wrap;
  }

  .dataset-main {
    width: calc(100% - 60px);
    flex: none;
  }

  .labels-area,
  .add-label-area {
    margin-left: 0;
  }

  .question-heading {
    flex-wrap: wrap;
  }

  .config-grid,
  .label-form,
  .result-columns,
  .item-metrics-grid {
    grid-template-columns: 1fr;
  }

  .run-footer {
    flex-direction: column;
    align-items: stretch;
  }

  .validation-hint {
    text-align: left;
  }

  .run-row {
    flex-wrap: wrap;
  }

  .intro-banner {
    align-items: flex-start;
    padding: 18px;
    border-radius: 24px;
  }
}
</style>
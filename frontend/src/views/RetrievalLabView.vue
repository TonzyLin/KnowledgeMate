
<script setup lang="ts">
import { ref, computed } from 'vue'
import {
  debugRetrieval,
  type RetrievalDebugResponse,
  type RetrievalResult,
} from '../api/retrieval'

const query = ref('')
const topK = ref(10)
const minSimilarity = ref(0.3)
const rerankTopN = ref(5)

const loading = ref(false)
const errorMessage = ref('')
const result = ref<RetrievalDebugResponse | null>(null)
const expandedId = ref<string | null>(null)

const sortedResults = computed(() => {
  return result.value?.results ?? []
})

function toggleExpand(id: string) {
  expandedId.value = expandedId.value === id ? null : id
}

function formatScore(value: number | null | undefined) {
  if (value === null || value === undefined) {
    return '-'
  }

  return value.toFixed(4)
}

function rankChange(item: RetrievalResult) {
  if (item.original_rank == null || item.rerank_rank == null) {
    return '—'
  }

  const difference = item.original_rank - item.rerank_rank

  if (difference > 0) {
    return `↑ 上升 ${difference} 位`
  }

  if (difference < 0) {
    return `↓ 下降 ${Math.abs(difference)} 位`
  }

  return '排名不变'
}

async function executeRetrieval() {
  if (!query.value.trim()) {
    errorMessage.value = '请输入检索问题'
    return
  }

  loading.value = true
  errorMessage.value = ''
  result.value = null
  expandedId.value = null

  try {
    result.value = await debugRetrieval({
      query: query.value.trim(),
      top_k: topK.value,
      min_similarity: minSimilarity.value,
      rerank_top_n: rerankTopN.value,
    })
  } catch (error) {
    errorMessage.value =
      error instanceof Error
        ? error.message
        : '检索请求失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

function clearResults() {
  query.value = ''
  result.value = null
  errorMessage.value = ''
  expandedId.value = null
}
</script>

<template>
  <div class="retrieval-page">
    <header class="page-header">
      <div>
        <h1>检索实验室</h1>
        <p>调试 KnowledgeMate 的混合检索与 Reranker 排序效果</p>
      </div>
      <span class="status">RAG DEBUG</span>
    </header>

    <section class="search-panel">
      <h2>检索配置</h2>

      <label class="field-label">检索问题</label>
      <textarea
        v-model="query"
        placeholder="输入你想从知识库中检索的问题..."
        rows="4"
        @keydown.ctrl.enter="executeRetrieval"
      />

      <div class="parameters">
        <div class="parameter">
          <label>初始召回数量 Top K</label>
          <input
            v-model.number="topK"
            type="number"
            min="1"
            max="20"
          />
        </div>

        <div class="parameter">
          <label>最低向量相似度</label>
          <input
            v-model.number="minSimilarity"
            type="number"
            min="0"
            max="1"
            step="0.05"
          />
        </div>

        <div class="parameter">
          <label>重排保留数量</label>
          <input
            v-model.number="rerankTopN"
            type="number"
            min="1"
            max="20"
          />
        </div>
      </div>

      <div class="actions">
        <button
          class="primary-button"
          :disabled="loading"
          @click="executeRetrieval"
        >
          {{ loading ? '正在检索...' : '执行检索' }}
        </button>

        <button
          class="secondary-button"
          :disabled="loading"
          @click="clearResults"
        >
          清空
        </button>
      </div>

      <p class="shortcut">快捷键：Ctrl + Enter 执行检索</p>

      <p v-if="errorMessage" class="error-message">
        {{ errorMessage }}
      </p>
    </section>

    <template v-if="result">
      <section class="statistics">
        <div class="stat-card">
          <span>初始召回数量</span>
          <strong>{{ result.retrieved_count }}</strong>
        </div>

        <div class="stat-card">
          <span>重排后数量</span>
          <strong>{{ result.reranked_count }}</strong>
        </div>

        <div class="stat-card">
          <span>检索问题</span>
          <strong class="query-stat">{{ result.query }}</strong>
        </div>
      </section>

      <section class="results-panel">
        <div class="results-header">
          <div>
            <h2>检索结果</h2>
            <p>按照 Reranker 最终排序展示</p>
          </div>
          <span>{{ sortedResults.length }} 条结果</span>
        </div>

        <div v-if="sortedResults.length === 0" class="empty-state">
          没有找到符合条件的文档片段。
          可以尝试更换关键词或降低相似度阈值。
        </div>

        <article
          v-for="item in sortedResults"
          :key="item.id"
          class="result-card"
        >
          <div class="result-top">
            <div class="rank">
              <span class="rank-number">
                #{{ item.rerank_rank ?? '-' }}
              </span>
              <span>最终排名</span>
            </div>

            <div class="rank-change">
              {{ rankChange(item) }}
            </div>

            <button
              class="expand-button"
              @click="toggleExpand(item.id)"
            >
              {{ expandedId === item.id ? '收起详情' : '展开详情' }}
            </button>
          </div>

          <div class="scores">
            <div>
              <span>向量相似度</span>
              <strong>{{ formatScore(item.similarity) }}</strong>
            </div>

            <div>
              <span>向量距离</span>
              <strong>{{ formatScore(item.distance) }}</strong>
            </div>

            <div>
              <span>关键词得分</span>
              <strong>{{ formatScore(item.keyword_score) }}</strong>
            </div>

            <div>
              <span>RRF 得分</span>
              <strong>{{ formatScore(item.hybrid_score) }}</strong>
            </div>

            <div>
              <span>Reranker 得分</span>
              <strong>{{ formatScore(item.rerank_score) }}</strong>
            </div>

            <div>
              <span>原始排名</span>
              <strong>#{{ item.original_rank ?? '-' }}</strong>
            </div>
          </div>

          <div class="content-preview">
            {{ item.content }}
          </div>

          <div v-if="expandedId === item.id" class="detail-panel">
            <h3>分块 ID</h3>
            <code>{{ item.id }}</code>

            <h3>完整文档内容</h3>
            <pre>{{ item.content }}</pre>

            <h3>Metadata</h3>
            <pre>{{ JSON.stringify(item.metadata, null, 2) }}</pre>
          </div>
        </article>
      </section>
    </template>
  </div>
</template>

<style scoped>
.retrieval-page {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 32px;
  background: #f5f7fb;
  color: #1f2937;
  box-sizing: border-box;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 28px;
}

.page-header h1 {
  margin: 0 0 8px;
  font-size: 28px;
}

.page-header p,
.results-header p {
  margin: 0;
  color: #6b7280;
}

.status {
  padding: 8px 14px;
  border-radius: 20px;
  background: #e0e7ff;
  color: #4338ca;
  font-size: 12px;
  font-weight: 700;
}

.search-panel,
.results-panel {
  padding: 24px;
  background: white;
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  margin-bottom: 24px;
}

.search-panel h2,
.results-header h2 {
  margin: 0 0 20px;
  font-size: 19px;
}

.field-label,
.parameter label {
  display: block;
  margin-bottom: 9px;
  font-size: 14px;
  font-weight: 600;
}

textarea,
.parameter input {
  box-sizing: border-box;
  width: 100%;
  padding: 12px;
  border: 1px solid #d1d5db;
  border-radius: 8px;
  font-size: 14px;
  outline: none;
}

textarea:focus,
.parameter input:focus {
  border-color: #6366f1;
}

textarea {
  resize: vertical;
}

.parameters {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 18px;
  margin-top: 20px;
}

.actions {
  display: flex;
  gap: 12px;
  margin-top: 22px;
}

button {
  cursor: pointer;
  border: none;
  border-radius: 7px;
  padding: 11px 20px;
  font-size: 14px;
}

button:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.primary-button {
  background: #4f46e5;
  color: white;
}

.secondary-button {
  background: #f3f4f6;
  color: #374151;
}

.shortcut {
  color: #9ca3af;
  font-size: 12px;
  margin-bottom: 0;
}

.error-message {
  color: #dc2626;
  margin-bottom: 0;
}

.statistics {
  display: grid;
  grid-template-columns: 1fr 1fr 2fr;
  gap: 16px;
  margin-bottom: 24px;
}

.stat-card {
  min-width: 0;
  padding: 20px;
  border-radius: 12px;
  border: 1px solid #e5e7eb;
  background: white;
}

.stat-card span {
  display: block;
  color: #6b7280;
  font-size: 13px;
  margin-bottom: 12px;
}

.stat-card strong {
  display: block;
  font-size: 27px;
}

.stat-card .query-stat {
  font-size: 14px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.results-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 22px;
}

.results-header h2 {
  margin-bottom: 6px;
}

.results-header > span {
  color: #6b7280;
  font-size: 13px;
}

.result-card {
  padding: 20px 0;
  border-top: 1px solid #e5e7eb;
}

.result-top {
  display: flex;
  align-items: center;
  gap: 18px;
  margin-bottom: 18px;
}

.rank {
  display: flex;
  align-items: center;
  gap: 9px;
  color: #6b7280;
  font-size: 13px;
}

.rank-number {
  color: #4338ca;
  font-size: 20px;
  font-weight: 700;
}

.rank-change {
  color: #059669;
  font-size: 13px;
}

.expand-button {
  margin-left: auto;
  background: #eef2ff;
  color: #4338ca;
}

.scores {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  margin-bottom: 18px;
}

.scores > div {
  padding: 12px;
  background: #f8fafc;
  border-radius: 8px;
}

.scores span {
  display: block;
  color: #6b7280;
  font-size: 12px;
  margin-bottom: 8px;
}

.scores strong {
  font-size: 16px;
}

.content-preview {
  padding: 14px;
  border-radius: 8px;
  background: #f8fafc;
  line-height: 1.7;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: 13px;
}

.detail-panel {
  margin-top: 18px;
  padding: 18px;
  background: #f8fafc;
  border-radius: 8px;
}

.detail-panel h3 {
  font-size: 14px;
  margin: 18px 0 10px;
}

.detail-panel h3:first-child {
  margin-top: 0;
}

.detail-panel code,
.detail-panel pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: 12px;
  line-height: 1.7;
}

.empty-state {
  padding: 40px 16px;
  text-align: center;
  color: #9ca3af;
}

@media (max-width: 768px) {
  .retrieval-page {
    padding: 16px;
  }

  .parameters,
  .statistics {
    grid-template-columns: 1fr;
  }

  .scores {
    grid-template-columns: repeat(2, 1fr);
  }

  .result-top {
    flex-wrap: wrap;
  }
}
</style>

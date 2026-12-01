
<script setup lang="ts">
import AppIcon from '../components/AppIcon.vue'
import { ref, computed } from 'vue'
import {
  debugRetrieval,
  type RetrievalDebugResponse,
  type RetrievalResult,
} from '../api/retrieval'

defineOptions({ name: 'RetrievalLabView' })

const query = ref('')
const topK = ref(10)
const minSimilarity = ref(0.35)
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
      <div class="topbar-left">
        <span class="header-icon"><AppIcon name="search" :size="20" /></span>
        <div>
          <h1>检索实验室</h1>
          <p>调试 KnowledgeMate 的混合检索与 Reranker 排序效果</p>
        </div>
      </div>
      <span class="status">RAG DEBUG</span>
    </header>

    <div class="scroll-wrap">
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
  </div>
</template>

<style scoped>
.retrieval-page {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 18px;
  background: transparent;
  color: var(--color-text);
  box-sizing: border-box;
}

.page-header {
  flex-shrink: 0;
  min-height: 74px;
  display: flex;
  justify-content: space-between;
  align-items: center;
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

.page-header h1 {
  margin: 0 0 3px;
  font-size: 22px;
  font-weight: 800;
  letter-spacing: -0.01em;
  color: var(--color-amber-strong);
}

.page-header p,
.results-header p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13.5px;
  font-weight: 600;
}

.scroll-wrap {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  max-width: 1180px;
  width: 100%;
  margin: 0 auto;
  padding: 6px 12px 36px;
  background: transparent;
}

.status {
  padding: 7px 16px;
  border-radius: var(--radius-full);
  background: var(--color-lavender);
  color: var(--color-lavender-ink);
  font-size: 13px;
  font-weight: 800;
  letter-spacing: 0.06em;
  box-shadow: var(--clay-shadow-badge);
}

.search-panel,
.results-panel {
  padding: 28px 32px;
  background: var(--clay-card-bg);
  border: 0;
  border-radius: var(--radius-cards);
  box-shadow: var(--clay-shadow-card);
  margin-bottom: 28px;
}

.search-panel h2,
.results-header h2 {
  margin: 0 0 20px;
  font-size: 22px;
  font-weight: 800;
  color: var(--color-amber-strong);
}

.field-label,
.parameter label {
  display: block;
  margin-bottom: 8px;
  padding-left: 4px;
  color: var(--color-text-strong);
  font-size: 13.5px;
  font-weight: 700;
}

textarea,
.parameter input {
  box-sizing: border-box;
  width: 100%;
  padding: 15px 18px;
  border: 0;
  border-radius: var(--radius-inputs);
  background: var(--clay-input-bg);
  color: var(--color-text-strong);
  font-size: 15px;
  font-weight: 600;
  outline: none;
  box-shadow: var(--clay-shadow-input);
  transition:
    box-shadow 300ms var(--clay-spring),
    background 260ms ease;
}

textarea:focus,
.parameter input:focus {
  background: #ffffff;
  box-shadow: var(--clay-shadow-input-focus);
}

textarea {
  resize: vertical;
}

.parameters {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 20px;
  margin-top: 22px;
}

.actions {
  display: flex;
  gap: 16px;
  margin-top: 24px;
}

button {
  cursor: pointer;
  border: 0;
  border-radius: var(--radius-buttons);
  padding: 13px 24px;
  font-size: 15px;
  font-weight: 700;
}

button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.primary-button {
  padding: 14px 30px;
  font-size: 16px;
  font-weight: 800;
}

.secondary-button {
  background: var(--clay-btn-cream-bg);
  color: var(--color-text-strong);
  box-shadow: var(--clay-shadow-soft);
}

.secondary-button:hover:not(:disabled) {
  background: var(--clay-card-lavender-bg);
  color: var(--color-lavender-ink);
  box-shadow: var(--clay-shadow-soft-hover);
}

.shortcut {
  color: var(--color-text-subtle);
  font-size: 12.5px;
  font-weight: 600;
  margin: 14px 0 0;
}

.error-message {
  margin: 16px 0 0;
  padding: 13px 18px;
  border-radius: 20px;
  background: var(--clay-card-peach-bg);
  color: var(--color-peach-ink);
  font-size: 14px;
  font-weight: 700;
  box-shadow: var(--clay-shadow-badge);
}

.statistics {
  display: grid;
  grid-template-columns: 1fr 1fr 2fr;
  gap: 24px;
  margin-bottom: 28px;
}

.stat-card {
  min-width: 0;
  padding: 24px;
  border-radius: var(--radius-cards);
  border: 0;
  background: var(--clay-card-bg);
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
  background: var(--clay-card-lavender-bg);
}

.stat-card:hover {
  transform: translateY(-4px);
  box-shadow: var(--clay-shadow-card-hover);
}

.stat-card span {
  display: block;
  color: var(--color-text-strong);
  opacity: 0.78;
  font-size: 13px;
  font-weight: 700;
  margin-bottom: 10px;
}

.stat-card strong {
  display: block;
  font-size: 30px;
  font-weight: 800;
  color: var(--color-amber-strong);
}

.stat-card .query-stat {
  font-size: 16px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.results-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 24px;
}

.results-header h2 {
  margin-bottom: 6px;
}

.results-header > span {
  padding: 6px 14px;
  border-radius: var(--radius-full);
  background: var(--color-sky);
  color: var(--color-sky-ink);
  font-size: 13px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

.result-card {
  padding: 24px;
  margin-bottom: 20px;
  border: 0;
  border-radius: 28px;
  background: var(--clay-card-white-bg);
  box-shadow: var(--clay-shadow-soft);
  transition:
    transform 300ms var(--clay-spring),
    box-shadow 300ms var(--clay-spring);
}

.result-card:last-child {
  margin-bottom: 0;
}

.result-card:hover {
  transform: translateY(-2px);
  box-shadow: var(--clay-shadow-soft-hover);
}

.result-top {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 18px;
}

.rank {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--color-text-muted);
  font-size: 13.5px;
  font-weight: 700;
}

.rank-number {
  padding: 5px 14px;
  border-radius: var(--radius-full);
  background: var(--color-clay-pink-light);
  color: var(--color-text-strong);
  font-size: 18px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

.rank-change {
  padding: 5px 13px;
  border-radius: var(--radius-full);
  background: var(--color-mint);
  color: var(--color-mint-ink);
  font-size: 13px;
  font-weight: 800;
  box-shadow: var(--clay-shadow-badge);
}

.expand-button {
  margin-left: auto;
  padding: 9px 18px;
  background: var(--clay-btn-sky-bg);
  color: var(--color-sky-ink);
  font-size: 13.5px;
  box-shadow: var(--clay-shadow-soft);
}

.expand-button:hover {
  box-shadow: var(--clay-shadow-soft-hover);
}

.scores {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 14px;
  margin-bottom: 18px;
}

.scores > div {
  padding: 14px 16px;
  background: var(--clay-input-bg);
  border-radius: 18px;
  box-shadow: var(--clay-shadow-input);
}

.scores span {
  display: block;
  color: var(--color-text-subtle);
  font-size: 12px;
  font-weight: 700;
  margin-bottom: 6px;
}

.scores strong {
  font-size: 17px;
  font-weight: 800;
  color: var(--color-amber-strong);
}

.content-preview {
  padding: 18px 20px;
  border-radius: 20px;
  background: var(--clay-card-bg);
  box-shadow: var(--clay-shadow-badge);
  color: var(--color-text-strong);
  line-height: 1.75;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: 14px;
}

.detail-panel {
  margin-top: 18px;
  padding: 20px 22px;
  background: var(--clay-card-lavender-bg);
  border-radius: 24px;
  box-shadow: var(--clay-shadow-soft);
}

.detail-panel h3 {
  font-size: 15px;
  color: var(--color-lavender-ink);
  margin: 18px 0 10px;
}

.detail-panel h3:first-child {
  margin-top: 0;
}

.detail-panel code,
.detail-panel pre {
  display: block;
  padding: 14px 16px;
  border-radius: 16px;
  background: rgba(255, 255, 255, 0.85);
  box-shadow: var(--clay-shadow-input);
  color: var(--color-text-strong);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: 12.5px;
  line-height: 1.7;
  margin: 0;
}

.empty-state {
  padding: 44px 18px;
  text-align: center;
  color: var(--color-text-muted);
  font-size: 14.5px;
  font-weight: 700;
}

@media (max-width: 768px) {
  .page-header {
    padding: 12px 18px;
    border-radius: 24px;
  }

  .scroll-wrap {
    padding: 4px 4px 28px;
  }

  .search-panel,
  .results-panel {
    padding: 20px;
    border-radius: 26px;
  }

  .parameters,
  .statistics {
    grid-template-columns: 1fr;
    gap: 16px;
  }

  .scores {
    grid-template-columns: repeat(2, 1fr);
  }

  .result-top {
    flex-wrap: wrap;
  }
}
</style>

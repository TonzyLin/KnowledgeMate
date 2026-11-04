import request from '../utils/request'

export interface EvaluationDataset {
  id: string
  name: string
  description: string | null
  created_at: string
  updated_at: string
  question_count: number
}

export interface EvaluationLabel {
  id: string
  question_id: string
  chunk_id: string
  document_id: string | null
  relevance_grade: number
  created_at: string
}

export interface EvaluationQuestion {
  id: string
  dataset_id: string
  question: string
  created_at: string
  relevance_labels: EvaluationLabel[]
}

export interface EvaluationRun {
  id: string
  dataset_id: string
  status: string
  parameters: {
    top_k?: number
    min_similarity?: number
    rerank_top_n?: number
    metric_k?: number
  }
  summary: {
    retrieval?: Record<string, number>
    reranked?: Record<string, number>
  }
  question_count: number
  created_at: string
}

export interface EvaluationRunItem {
  id: string
  run_id: string
  question_id: string
  retrieval_metrics: Record<string, number>
  reranked_metrics: Record<string, number>
  retrieved_results: EvaluationResultItem[]
  reranked_results: EvaluationResultItem[]
  created_at: string
}

export interface EvaluationResultItem {
  chunk_id: string
  metadata: Record<string, unknown>
  similarity: number | null
  keyword_score: number | null
  hybrid_score: number | null
  rerank_score: number | null
  original_rank: number | null
  rerank_rank: number | null
}

export interface EvaluationRunDetail extends EvaluationRun {
  items: EvaluationRunItem[]
  question_map?: Record<string, string>
}

export interface EvaluationMetricDefinition {
  key: string
  name: string
  description: string
  formula: string
  range: string
}

export interface EvaluationMetricDefinitions {
  k_note: string
  metrics: EvaluationMetricDefinition[]
}

export interface DatasetImportLabel {
  chunk_id: string
  document_id?: string | null
  relevance_grade: number
}

export interface DatasetImportQuestion {
  question: string
  labels?: DatasetImportLabel[]
}

export interface DatasetExportPayload {
  version: number
  name: string
  description: string | null
  exported_at: string
  questions: DatasetImportQuestion[]
}

export interface DatasetImportResult {
  dataset_id: string
  name: string
  question_count: number
  label_count: number
  warnings: string[]
}

export interface EvaluationRunRequest {
  top_k: number
  min_similarity: number
  rerank_top_n: number
  metric_k: number
}

// 数据集管理

export function createEvaluationDataset(data: {
  name: string
  description?: string | null
}) {
  return request.post('/evaluation/datasets', data)
}

export function getEvaluationDatasets(params?: {
  limit?: number
  offset?: number
}) {
  return request.get('/evaluation/datasets', { params })
}

export function getEvaluationDataset(datasetId: string) {
  return request.get(`/evaluation/datasets/${datasetId}`)
}

export function updateEvaluationDataset(
  datasetId: string,
  data: {
    name?: string
    description?: string | null
  },
) {
  return request.patch(`/evaluation/datasets/${datasetId}`, data)
}

export function deleteEvaluationDataset(
  datasetId: string,
  force = false,
) {
  return request.delete(`/evaluation/datasets/${datasetId}`, {
    params: force ? { force: true } : undefined,
  })
}

export async function exportEvaluationDataset(
  datasetId: string,
): Promise<DatasetExportPayload> {
  const result = await request.get(
    `/evaluation/datasets/${datasetId}/export`,
  )

  return result as unknown as DatasetExportPayload
}

export interface DatasetImportPayload {
  name: string
  description?: string | null
  questions: DatasetImportQuestion[]
}

export async function importEvaluationDataset(
  payload: DatasetImportPayload,
): Promise<DatasetImportResult> {
  const result = await request.post(
    '/evaluation/datasets/import',
    payload,
  )

  return result as unknown as DatasetImportResult
}

// 测试问题

export function createEvaluationQuestion(
  datasetId: string,
  data: { question: string },
) {
  return request.post(
    `/evaluation/datasets/${datasetId}/questions`,
    data,
  )
}

export function getEvaluationQuestions(datasetId: string) {
  return request.get(
    `/evaluation/datasets/${datasetId}/questions`,
  )
}

export function deleteEvaluationQuestion(questionId: string) {
  return request.delete(`/evaluation/questions/${questionId}`)
}

// 相关性标注

export function createRelevanceLabel(
  questionId: string,
  data: {
    chunk_id: string
    document_id?: string | null
    relevance_grade: number
  },
) {
  return request.post(
    `/evaluation/questions/${questionId}/labels`,
    data,
  )
}

export function deleteRelevanceLabel(labelId: string) {
  return request.delete(`/evaluation/labels/${labelId}`)
}

// 评估执行和历史

export function executeEvaluation(
  datasetId: string,
  data: EvaluationRunRequest,
) {
  return request.post(
    `/evaluation/datasets/${datasetId}/runs`,
    data,
  )
}

export function getEvaluationRuns(datasetId: string) {
  return request.get(
    `/evaluation/datasets/${datasetId}/runs`,
  )
}

export function getEvaluationRunDetail(runId: string) {
  return request.get(`/evaluation/runs/${runId}`)
}
export async function updateEvaluationQuestion(
  questionId: string,
  question: string,
) {
  return request.patch(`/evaluation/questions/${questionId}`, {
    question,
  })
}

export async function updateRelevanceLabel(
  labelId: string,
  relevanceGrade: number,
) {
  return request.patch(`/evaluation/labels/${labelId}`, {
    relevance_grade: relevanceGrade,
  })
}

export async function getEvaluationMetricDefinitions(): Promise<EvaluationMetricDefinitions> {
  const result = await request.get('/evaluation/metrics')

  return result as unknown as EvaluationMetricDefinitions
}

/**
 * 导出评估报告。
 *
 * markdown 直接作为字符串返回，交由调用方触发下载。
 */
export async function exportEvaluationReport(
  runId: string,
  format: 'json' | 'markdown' = 'markdown',
): Promise<string> {
  const baseURL = import.meta.env.VITE_API_BASE_URL
  const token = localStorage.getItem('access_token')

  const response = await fetch(
    `${baseURL}/evaluation/runs/${runId}/report?format=${format}`,
    {
      method: 'GET',
      headers: {
        Accept: format === 'markdown' ? 'text/markdown' : 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    },
  )

  if (response.status === 401) {
    localStorage.removeItem('access_token')
    window.location.href = '/login'
    throw new Error('登录状态已失效，请重新登录')
  }

  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `导出失败：${response.status}`)
  }

  return response.text()
}

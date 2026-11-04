
import request from '../utils/request'

export interface RetrievalDebugRequest {
  query: string
  top_k: number
  min_similarity: number
  rerank_top_n: number
}

export interface RetrievalResult {
  id: string
  content: string
  metadata: Record<string, unknown>
  distance: number | null
  similarity: number | null
  keyword_score: number | null
  hybrid_score: number | null
  rerank_score: number | null
  rerank_rank: number | null
  original_rank: number | null
}

export interface RetrievalDebugResponse {
  query: string
  retrieved_count: number
  reranked_count: number
  results: RetrievalResult[]
}

export async function debugRetrieval(
  data: RetrievalDebugRequest,
): Promise<RetrievalDebugResponse> {
  return await request.post(
    '/retrieval/debug',
    data,
  ) as unknown as RetrievalDebugResponse
}

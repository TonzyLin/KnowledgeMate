
import request from '../utils/request'
import type { Source } from './chat'

export interface ConversationItem {
  conversation_id: string
  title: string
  created_at: string
  updated_at: string
}

export interface ConversationMessage {
  message_id: string
  role: 'user' | 'assistant'
  content: string
  sources: Source[]
  sequence: number
  created_at: string
}

export interface ConversationHistory {
  conversation_id: string
  title: string
  messages: ConversationMessage[]
}

export interface ConversationListResponse {
  conversations: ConversationItem[]
}

export async function getConversations(
  limit = 30,
  offset = 0,
): Promise<ConversationListResponse> {
  const result = await request.get('/conversations', {
    params: { limit, offset },
  })

  return result as unknown as ConversationListResponse
}

export async function getConversationHistory(
  conversationId: string,
): Promise<ConversationHistory> {
  const result = await request.get(
    `/conversations/${encodeURIComponent(conversationId)}`,
  )

  return result as unknown as ConversationHistory
}

/**
 * 重命名会话。
 *
 * 只改标题，不会影响会话在「最近对话」里的排序。
 */
export async function renameConversation(
  conversationId: string,
  title: string,
): Promise<ConversationItem> {
  const result = await request.patch(
    `/conversations/${encodeURIComponent(conversationId)}`,
    { title },
  )

  return result as unknown as ConversationItem
}

/** 删除会话及其全部消息。 */
export async function deleteConversation(
  conversationId: string,
): Promise<void> {
  await request.delete(
    `/conversations/${encodeURIComponent(conversationId)}`,
  )
}

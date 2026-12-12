import { api, API_BASE_URL } from '../services/axios'
import { useAuthStore } from '../store/authStore'
import { AIChatRequest, AIChatResponse, AIMessage, AIChatSession } from '../types/ai'

export const sendChatMessageApi = async (data: AIChatRequest): Promise<AIChatResponse> => {
  const response = await api.post<{ success: boolean; data: AIChatResponse }>('/ai/chat', data)
  return response.data.data
}

export const streamChatMessageApi = async (
  data: AIChatRequest,
  callbacks: {
    onSession?: (sessionId: string) => void
    onDelta?: (delta: string) => void
    onDone?: (payload: AIChatResponse) => void
  }
): Promise<AIChatResponse | null> => {
  const token = useAuthStore.getState().accessToken
  const response = await fetch(`${API_BASE_URL}/ai/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(data),
  })

  if (!response.ok || !response.body) {
    throw new Error(`Streaming failed with status ${response.status}`)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let finalPayload: AIChatResponse | null = null

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n\n')
    buffer = lines.pop() || ''

    for (const chunk of lines) {
      const dataLine = chunk
        .split('\n')
        .find((l) => l.startsWith('data: '))
      if (!dataLine) continue
      try {
        const evt = JSON.parse(dataLine.slice(6))
        if (evt.type === 'session' && evt.sessionId) {
          callbacks.onSession?.(evt.sessionId)
        } else if (evt.type === 'delta' && typeof evt.content === 'string') {
          callbacks.onDelta?.(evt.content)
        } else if (evt.type === 'done' && evt.message) {
          finalPayload = { message: evt.message, sessionId: evt.sessionId }
          callbacks.onDone?.(finalPayload)
        }
      } catch {
        // skip malformed SSE chunk
      }
    }
  }

  return finalPayload
}

export const getChatHistoryApi = async (sessionId: string): Promise<AIMessage[]> => {
  const response = await api.get<{ success: boolean; data: AIMessage[] }>(`/ai/chat/${sessionId}`)
  return response.data.data
}

export const getChatSessionsApi = async (): Promise<AIChatSession[]> => {
  const response = await api.get<{ success: boolean; data: AIChatSession[] }>('/ai/sessions')
  return response.data.data
}

export const deleteChatSessionApi = async (sessionId: string): Promise<void> => {
  await api.delete(`/ai/sessions/${sessionId}`)
}

export interface RagDocument {
  id: string
  title: string
  category: string
  summary: string
  content: string
  tags?: string[]
  version?: string
  updatedAt?: string
  relevance_score?: number
}

export const getRagDocumentsApi = async (category?: string): Promise<RagDocument[]> => {
  const response = await api.get<{ success: boolean; data: { documents: RagDocument[]; total: number } }>(
    '/rag/documents',
    { params: category && category !== 'ALL' ? { category } : undefined }
  )
  return response.data.data.documents
}

export const searchRagApi = async (query: string, category?: string, topK = 5): Promise<RagDocument[]> => {
  const response = await api.post<{ success: boolean; data: { results: RagDocument[]; total: number } }>(
    '/rag/search',
    { query, category: category && category !== 'ALL' ? category : undefined, top_k: topK }
  )
  return response.data.data.results
}

export const indexRagDocumentApi = async (doc: {
  id: string
  title: string
  category: string
  content: string
  summary?: string
  tags?: string[]
}): Promise<RagDocument> => {
  const response = await api.post<{ success: boolean; data: RagDocument }>('/rag/index', doc)
  return response.data.data
}

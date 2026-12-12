import { useEffect, useRef, useState, useCallback } from 'react'
import { useQuery, useMutation, useQueryClient, useInfiniteQuery } from '@tanstack/react-query'
import {
  getChatChannelsApi,
  createChatChannelApi,
  getChatMessagesApi,
  sendChatMessageApi,
  updateChatMessageApi,
  deleteChatMessageApi,
  addMessageReactionApi
} from '../api/chat'
import { API_BASE_URL } from '../services/axios'
import { useAuthStore } from '../store/authStore'
import { SendMessagePayload, ChatType } from '../types/chat'

export const useChatChannels = () => {
  return useQuery({
    queryKey: ['chat-channels'],
    queryFn: getChatChannelsApi,
    refetchInterval: 15000, // Poll every 15s
  })
}

export const useCreateChatChannel = () => {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (payload: { name: string; type?: ChatType; participant_ids?: string[] }) =>
      createChatChannelApi(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['chat-channels'] })
    },
  })
}

export const useChatMessages = (channelId: string) => {
  return useInfiniteQuery({
    queryKey: ['chat-messages', channelId],
    queryFn: ({ pageParam }) => getChatMessagesApi(channelId, pageParam as string | undefined),
    getNextPageParam: (lastPage) => lastPage.next_cursor || undefined,
    initialPageParam: undefined as string | undefined,
    enabled: !!channelId,
    refetchInterval: 5000, // Poll active chat frequently
  })
}

export const useSendChatMessage = () => {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ channelId, payload }: { channelId: string; payload: SendMessagePayload }) => 
      sendChatMessageApi(channelId, payload),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ['chat-messages', variables.channelId] })
      queryClient.invalidateQueries({ queryKey: ['chat-channels'] })
    },
  })
}

export const useUpdateChatMessage = () => {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ messageId, content }: { messageId: string; content: string }) => 
      updateChatMessageApi(messageId, content),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ['chat-messages', updated.channel_id] })
      queryClient.invalidateQueries({ queryKey: ['chat-channels'] })
    },
  })
}

export const useDeleteChatMessage = () => {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: deleteChatMessageApi,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['chat-messages'] })
      queryClient.invalidateQueries({ queryKey: ['chat-channels'] })
    },
  })
}

export const useAddReaction = () => {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ messageId, emoji }: { messageId: string; emoji: string }) => 
      addMessageReactionApi(messageId, emoji),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ['chat-messages', updated.channel_id] })
    },
  })
}

/**
 * Subscribe to real-time WebSocket updates for an active Team Chat channel.
 */
export const useChatWebSocket = (channelId: string, currentUserId?: string) => {
  const queryClient = useQueryClient()
  const accessToken = useAuthStore((state) => state.accessToken)
  const [isConnected, setIsConnected] = useState(false)
  const [typingUser, setTypingUser] = useState<string | null>(null)
  const wsRef = useRef<WebSocket | null>(null)
  const typingClearTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    if (!channelId || !accessToken || typeof window === 'undefined') {
      setIsConnected(false)
      return
    }

    let wsUrl: string
    try {
      const apiUrl = new URL(API_BASE_URL, window.location.origin)
      apiUrl.protocol = apiUrl.protocol === 'https:' ? 'wss:' : 'ws:'
      const trimmedPath = apiUrl.pathname.replace(/\/+$/, '')
      wsUrl = `${apiUrl.origin}${trimmedPath}/chats/${channelId}/ws?token=${encodeURIComponent(accessToken)}`
    } catch {
      return
    }

    let closedByCleanup = false
    const ws = new WebSocket(wsUrl)
    wsRef.current = ws

    const pingInterval = setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ event: 'ping' }))
      }
    }, 25000)

    ws.onopen = () => {
      if (!closedByCleanup) setIsConnected(true)
    }

    ws.onmessage = (evt) => {
      try {
        const data = JSON.parse(evt.data)
        if (
          data.event === 'message.created' ||
          data.event === 'message.updated' ||
          data.event === 'message.deleted' ||
          data.event === 'reaction.updated'
        ) {
          queryClient.invalidateQueries({ queryKey: ['chat-messages', channelId] })
          queryClient.invalidateQueries({ queryKey: ['chat-channels'] })
        } else if (data.event === 'typing' && data.user_id && data.user_id !== currentUserId) {
          setTypingUser(data.user_name || 'Someone')
          if (typingClearTimer.current) clearTimeout(typingClearTimer.current)
          typingClearTimer.current = setTimeout(() => setTypingUser(null), 3000)
        }
      } catch {
        // Ignore non-JSON heartbeat payloads
      }
    }

    ws.onerror = () => {
      setIsConnected(false)
    }

    ws.onclose = () => {
      setIsConnected(false)
    }

    return () => {
      closedByCleanup = true
      clearInterval(pingInterval)
      if (typingClearTimer.current) clearTimeout(typingClearTimer.current)
      setTypingUser(null)
      if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
        ws.close()
      }
      wsRef.current = null
    }
  }, [channelId, accessToken, currentUserId, queryClient])

  const sendTyping = useCallback(() => {
    const ws = wsRef.current
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ event: 'typing' }))
    }
  }, [])

  return { isConnected, typingUser, sendTyping }
}

'use client'

import { useState, useRef, useEffect } from 'react'
import { motion } from 'framer-motion'
import {
  Send,
  Paperclip,
  Smile,
  Hash,
  Users,
  User,
  Lock,
  Image as ImageIcon,
  MessageSquare,
  Search,
  Trash2,
  X,
  FileText,
} from 'lucide-react'
import { ChatChannel } from '@/types/chat'
import {
  useChatMessages,
  useSendChatMessage,
  useAddReaction,
  useDeleteChatMessage,
  useChatWebSocket,
} from '@/hooks/useChat'
import { uploadDocumentApi } from '@/api/document'
import { format } from 'date-fns'

interface ChatWindowProps {
  channel: ChatChannel | null
  currentUserId: string
}

const QUICK_EMOJIS = ['👍', '🚀', '✅', '🎉', '❤️', '🔥']

const getChannelIcon = (type: string) => {
  switch (type) {
    case 'group':
      return <Users size={20} className="text-blue-400" />
    case 'department':
      return <Hash size={20} className="text-emerald-400" />
    case 'project':
      return <Lock size={20} className="text-amber-400" />
    default:
      return <User size={20} className="text-muted-foreground" />
  }
}

export function ChatWindow({ channel, currentUserId }: ChatWindowProps) {
  const [message, setMessage] = useState('')
  const [showSearch, setShowSearch] = useState(false)
  const [searchFilter, setSearchFilter] = useState('')
  const [showEmojiPicker, setShowEmojiPicker] = useState(false)
  const [isUploading, setIsUploading] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const imageInputRef = useRef<HTMLInputElement>(null)

  const { data: messagesData, isLoading } = useChatMessages(channel?.id || '')
  const { isConnected, typingUser, sendTyping } = useChatWebSocket(channel?.id || '', currentUserId)
  const sendMessage = useSendChatMessage()
  const addReaction = useAddReaction()
  const deleteMessage = useDeleteChatMessage()

  const rawMessages = messagesData?.pages.flatMap((page) => page.messages) || []
  const messages = searchFilter.trim()
    ? rawMessages.filter((m) => m.content.toLowerCase().includes(searchFilter.trim().toLowerCase()))
    : rawMessages

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    if (!searchFilter.trim()) {
      scrollToBottom()
    }
  }, [rawMessages.length, searchFilter])

  if (!channel) {
    return (
      <div className="flex flex-1 items-center justify-center bg-background/50">
        <div className="text-center text-muted-foreground">
          <MessageSquare size={48} className="mx-auto mb-4 opacity-20" />
          <p>Select a conversation to start chatting</p>
        </div>
      </div>
    )
  }

  const isDM = channel.type === 'direct'
  const displayName = isDM
    ? channel.participants.map((p) => `${p.first_name} ${p.last_name}`).join(', ')
    : channel.name

  const handleSend = (e: React.FormEvent) => {
    e.preventDefault()
    if (!message.trim()) return

    sendMessage.mutate({
      channelId: channel.id,
      payload: {
        content: message.trim(),
        type: 'text',
      },
    })
    setMessage('')
    setShowEmojiPicker(false)
  }

  const handleFileUpload = async (file: File | undefined, msgType: 'file' | 'image') => {
    if (!file || isUploading) return
    setIsUploading(true)
    try {
      const uploaded = await uploadDocumentApi(file)
      sendMessage.mutate({
        channelId: channel.id,
        payload: {
          content: `Shared ${msgType === 'image' ? 'image' : 'file'}: ${file.name}`,
          type: msgType,
          file_url: uploaded.download_url || uploaded.storage_path,
        },
      })
    } catch (err) {
      console.error('Failed to upload chat attachment:', err)
    } finally {
      setIsUploading(false)
    }
  }

  return (
    <div className="flex flex-1 flex-col bg-background">
      {/* Header */}
      <div className="flex h-16 items-center justify-between border-b border-border/40 px-6 bg-card/30 backdrop-blur-md">
        <div className="flex items-center gap-4">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-card border border-border/40">
            {getChannelIcon(channel.type)}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="font-semibold text-foreground">{displayName}</h2>
              {isConnected && (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-medium text-emerald-500 border border-emerald-500/20">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" />
                  Live
                </span>
              )}
            </div>
            <p className="text-xs text-muted-foreground">
              {typingUser ? `${typingUser} is typing...` : `${channel.participants.length} participants`}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {showSearch && (
            <div className="flex items-center gap-1 rounded-lg border border-border/40 bg-background/70 px-2.5 py-1">
              <input
                type="text"
                value={searchFilter}
                onChange={(e) => setSearchFilter(e.target.value)}
                placeholder="Filter messages..."
                className="w-36 bg-transparent text-xs outline-none"
                autoFocus
              />
              {searchFilter && (
                <button
                  type="button"
                  onClick={() => setSearchFilter('')}
                  className="text-muted-foreground hover:text-foreground"
                >
                  <X size={13} />
                </button>
              )}
            </div>
          )}
          <button
            type="button"
            suppressHydrationWarning
            onClick={() => {
              setShowSearch(!showSearch)
              if (showSearch) setSearchFilter('')
            }}
            title="Search in channel"
            className={`rounded-lg p-2 transition-colors cursor-pointer ${
              showSearch ? 'bg-primary/20 text-accent' : 'text-muted-foreground hover:bg-card hover:text-foreground'
            }`}
          >
            <Search size={18} />
          </button>
        </div>
      </div>

      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto p-6 space-y-6">
        {isLoading ? (
          <div className="flex h-full items-center justify-center">
            <div className="h-8 w-8 animate-spin rounded-full border-4 border-accent border-t-transparent" />
          </div>
        ) : messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-muted-foreground space-y-2">
            <p>{searchFilter ? 'No messages match your search.' : 'No messages yet.'}</p>
            {!searchFilter && <p className="text-sm">Be the first to say hello!</p>}
          </div>
        ) : (
          messages.map((msg, idx) => {
            const isMe = msg.sender_id === currentUserId
            const showAvatar = !isMe && (idx === 0 || messages[idx - 1].sender_id !== msg.sender_id)

            return (
              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                key={msg.id}
                className={`group flex gap-3 ${isMe ? 'flex-row-reverse' : ''}`}
              >
                {!isMe && (
                  <div className="w-8 shrink-0">
                    {showAvatar ? (
                      <div className="h-8 w-8 rounded-full bg-primary/20 flex items-center justify-center text-xs font-bold text-accent">
                        {msg.sender.first_name?.[0] || 'U'}
                        {msg.sender.last_name?.[0] || ''}
                      </div>
                    ) : null}
                  </div>
                )}
                <div className={`flex flex-col ${isMe ? 'items-end' : 'items-start'} max-w-[70%]`}>
                  {showAvatar && (
                    <span className="text-xs font-medium text-muted-foreground mb-1 ml-1">
                      {msg.sender.first_name} {msg.sender.last_name}
                    </span>
                  )}
                  <div className="relative flex items-center gap-1.5">
                    <div
                      className={`rounded-2xl px-4 py-2 text-sm ${
                        msg.is_deleted
                          ? 'bg-muted/40 text-muted-foreground italic border border-border/30'
                          : isMe
                          ? 'bg-accent text-white rounded-tr-sm'
                          : 'bg-card border border-border/40 text-foreground rounded-tl-sm'
                      }`}
                    >
                      {msg.type !== 'text' && msg.file_url && !msg.is_deleted ? (
                        <div className="flex items-center gap-2">
                          <FileText size={15} className="shrink-0" />
                          <span>{msg.content}</span>
                        </div>
                      ) : (
                        msg.content
                      )}
                    </div>

                    {!msg.is_deleted && (
                      <div className="opacity-0 group-hover:opacity-100 flex items-center gap-0.5 rounded-lg border border-border/40 bg-card/90 px-1 py-0.5 transition-opacity">
                        {QUICK_EMOJIS.slice(0, 3).map((em) => (
                          <button
                            key={em}
                            type="button"
                            onClick={() => addReaction.mutate({ messageId: msg.id, emoji: em })}
                            className="px-1 text-xs hover:scale-110 transition-transform cursor-pointer"
                            title={`React ${em}`}
                          >
                            {em}
                          </button>
                        ))}
                        {isMe && (
                          <button
                            type="button"
                            onClick={() => deleteMessage.mutate(msg.id)}
                            className="p-1 text-muted-foreground hover:text-rose-500 cursor-pointer"
                            title="Delete message"
                          >
                            <Trash2 size={12} />
                          </button>
                        )}
                      </div>
                    )}
                  </div>

                  {msg.reactions && msg.reactions.length > 0 && (
                    <div className="flex flex-wrap gap-1 mt-1">
                      {msg.reactions.map((r) => (
                        <button
                          key={r.emoji}
                          type="button"
                          onClick={() => addReaction.mutate({ messageId: msg.id, emoji: r.emoji })}
                          className="inline-flex items-center gap-1 rounded-full border border-border/40 bg-card/60 px-2 py-0.5 text-[11px] hover:border-accent cursor-pointer"
                        >
                          <span>{r.emoji}</span>
                          <span className="font-mono text-[10px] text-muted-foreground">{r.count}</span>
                        </button>
                      ))}
                    </div>
                  )}

                  <span className="text-[10px] text-muted-foreground mt-1 mx-1">
                    {format(new Date(msg.created_at), 'h:mm a')}
                    {msg.is_edited && !msg.is_deleted ? ' • edited' : ''}
                  </span>
                </div>
              </motion.div>
            )
          })
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input Area */}
      <div className="relative p-4 border-t border-border/40 bg-card/30 backdrop-blur-md">
        {showEmojiPicker && (
          <div className="mb-2 flex w-fit items-center gap-1.5 rounded-xl border border-border/40 bg-card px-3 py-1.5 shadow-lg">
            {QUICK_EMOJIS.map((em) => (
              <button
                key={em}
                type="button"
                onClick={() => setMessage((prev) => `${prev}${em}`)}
                className="text-base hover:scale-125 transition-transform cursor-pointer px-1"
              >
                {em}
              </button>
            ))}
          </div>
        )}

        <input
          ref={fileInputRef}
          type="file"
          className="hidden"
          onChange={(e) => {
            handleFileUpload(e.target.files?.[0], 'file')
            e.target.value = ''
          }}
        />
        <input
          ref={imageInputRef}
          type="file"
          accept="image/*"
          className="hidden"
          onChange={(e) => {
            handleFileUpload(e.target.files?.[0], 'image')
            e.target.value = ''
          }}
        />

        <form onSubmit={handleSend} className="flex items-end gap-2">
          <div className="flex-1 rounded-xl border border-border/40 bg-background/50 focus-within:border-accent transition-colors overflow-hidden">
            <textarea
              value={message}
              onChange={(e) => {
                setMessage(e.target.value)
                sendTyping()
              }}
              placeholder={isUploading ? 'Uploading attachment...' : 'Type a message...'}
              className="w-full resize-none bg-transparent px-4 py-3 text-sm outline-none max-h-32 min-h-[44px]"
              rows={1}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  handleSend(e)
                }
              }}
            />
            <div className="flex items-center justify-between px-3 pb-2">
              <div className="flex items-center gap-1 text-muted-foreground">
                <button
                  type="button"
                  suppressHydrationWarning
                  disabled={isUploading}
                  onClick={() => fileInputRef.current?.click()}
                  title="Attach file"
                  className="rounded p-1.5 hover:bg-card hover:text-foreground transition-colors cursor-pointer disabled:opacity-50"
                >
                  <Paperclip size={18} />
                </button>
                <button
                  type="button"
                  suppressHydrationWarning
                  disabled={isUploading}
                  onClick={() => imageInputRef.current?.click()}
                  title="Attach image"
                  className="rounded p-1.5 hover:bg-card hover:text-foreground transition-colors cursor-pointer disabled:opacity-50"
                >
                  <ImageIcon size={18} />
                </button>
                <button
                  type="button"
                  suppressHydrationWarning
                  onClick={() => setShowEmojiPicker((prev) => !prev)}
                  title="Insert emoji"
                  className={`rounded p-1.5 transition-colors cursor-pointer ${
                    showEmojiPicker ? 'bg-card text-accent' : 'hover:bg-card hover:text-foreground'
                  }`}
                >
                  <Smile size={18} />
                </button>
              </div>
            </div>
          </div>
          <button
            type="submit"
            suppressHydrationWarning
            disabled={!message.trim() || sendMessage.isPending || isUploading}
            className="flex h-[44px] w-[44px] shrink-0 items-center justify-center rounded-xl bg-accent text-white transition-transform hover:scale-105 active:scale-95 disabled:opacity-50 disabled:hover:scale-100 cursor-pointer"
          >
            {sendMessage.isPending ? (
              <div className="h-5 w-5 animate-spin rounded-full border-2 border-white border-t-transparent" />
            ) : (
              <Send size={18} className="ml-1" />
            )}
          </button>
        </form>
      </div>
    </div>
  )
}

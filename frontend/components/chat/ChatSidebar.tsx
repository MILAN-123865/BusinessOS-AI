'use client'

import { useState } from 'react'
import { Search, Plus, Hash, Users, User, Lock, X } from 'lucide-react'
import { ChatChannel, ChatType } from '@/types/chat'
import { useCreateChatChannel } from '@/hooks/useChat'
import { formatDistanceToNow } from 'date-fns'

interface ChatSidebarProps {
  channels: ChatChannel[]
  activeChannelId: string | null
  onSelectChannel: (id: string) => void
}

const getChannelIcon = (type: string) => {
  switch (type) {
    case 'group': return <Users size={16} className="text-blue-400" />
    case 'department': return <Hash size={16} className="text-emerald-400" />
    case 'project': return <Lock size={16} className="text-amber-400" />
    default: return <User size={16} className="text-muted-foreground" />
  }
}

export function ChatSidebar({ channels, activeChannelId, onSelectChannel }: ChatSidebarProps) {
  const [searchQuery, setSearchQuery] = useState('')
  const [showCreateForm, setShowCreateForm] = useState(false)
  const [newChannelName, setNewChannelName] = useState('')
  const [newChannelType, setNewChannelType] = useState<ChatType>('group')
  const createChannel = useCreateChatChannel()

  const handleCreateChannel = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newChannelName.trim() || createChannel.isPending) return
    try {
      const created = await createChannel.mutateAsync({
        name: newChannelName.trim(),
        type: newChannelType,
      })
      setNewChannelName('')
      setShowCreateForm(false)
      onSelectChannel(created.id)
    } catch (err) {
      console.error('Failed to create channel:', err)
    }
  }

  const filteredChannels = channels.filter(c => {
    if (!c.name) {
      // DM channel, match participant name
      return c.participants.some(p => 
        `${p.first_name} ${p.last_name}`.toLowerCase().includes(searchQuery.toLowerCase())
      )
    }
    return c.name.toLowerCase().includes(searchQuery.toLowerCase())
  })

  return (
    <div className="flex w-80 flex-col border-r border-border/40 bg-card/30 backdrop-blur-md">
      <div className="flex h-16 items-center justify-between border-b border-border/40 px-4">
        <h2 className="text-lg font-semibold">Messages</h2>
        <button
          type="button"
          suppressHydrationWarning
          onClick={() => setShowCreateForm(!showCreateForm)}
          title={showCreateForm ? 'Close' : 'New Channel'}
          className="rounded-lg p-2 text-muted-foreground hover:bg-primary/20 hover:text-accent transition-colors cursor-pointer"
        >
          {showCreateForm ? <X size={20} /> : <Plus size={20} />}
        </button>
      </div>

      {showCreateForm && (
        <form onSubmit={handleCreateChannel} className="p-3 border-b border-border/40 bg-card/60 space-y-2">
          <input
            type="text"
            value={newChannelName}
            onChange={(e) => setNewChannelName(e.target.value)}
            placeholder="Channel name..."
            required
            className="w-full rounded-lg border border-border/40 bg-background/70 px-3 py-1.5 text-sm outline-none focus:border-accent"
          />
          <div className="flex items-center gap-2">
            <select
              value={newChannelType}
              onChange={(e) => setNewChannelType(e.target.value as ChatType)}
              className="flex-1 rounded-lg border border-border/40 bg-background/70 px-2 py-1.5 text-xs outline-none focus:border-accent"
            >
              <option value="group">Group Channel</option>
              <option value="department">Department</option>
              <option value="project">Project Room</option>
            </select>
            <button
              type="submit"
              disabled={!newChannelName.trim() || createChannel.isPending}
              className="rounded-lg bg-accent px-3 py-1.5 text-xs font-semibold text-white hover:opacity-90 disabled:opacity-50 cursor-pointer"
            >
              {createChannel.isPending ? 'Creating...' : 'Create'}
            </button>
          </div>
        </form>
      )}

      <div className="p-4 border-b border-border/40">
        <div className="relative">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <input
            type="text"
            placeholder="Search messages..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full rounded-lg border border-border/40 bg-background/50 py-2 pl-9 pr-4 text-sm outline-none focus:border-accent transition-colors"
          />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2">
        {filteredChannels.length === 0 ? (
          <div className="p-4 text-center text-sm text-muted-foreground">
            No conversations found.
          </div>
        ) : (
          <div className="space-y-1">
            {filteredChannels.map((channel) => {
              const isActive = channel.id === activeChannelId
              const isDM = channel.type === 'direct'
              const displayName = isDM 
                ? channel.participants.map(p => `${p.first_name} ${p.last_name}`).join(', ') 
                : channel.name

              return (
                <button
                  key={channel.id}
                  onClick={() => onSelectChannel(channel.id)}
                  className={`w-full flex items-center gap-3 rounded-lg p-3 text-left transition-all ${
                    isActive ? 'bg-primary/20 text-foreground' : 'hover:bg-card/60'
                  }`}
                >
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-card border border-border/40">
                    {getChannelIcon(channel.type)}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between">
                      <p className={`truncate text-sm font-medium ${isActive ? 'text-accent' : ''}`}>
                        {displayName}
                      </p>
                      {channel.last_message && (
                        <span className="text-[10px] text-muted-foreground shrink-0">
                          {formatDistanceToNow(new Date(channel.last_message.created_at), { addSuffix: true })}
                        </span>
                      )}
                    </div>
                    <div className="flex items-center justify-between gap-2 mt-1">
                      <p className="truncate text-xs text-muted-foreground">
                        {channel.last_message?.content || 'No messages yet'}
                      </p>
                      {channel.unread_count > 0 && (
                        <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-accent text-[9px] font-bold text-white">
                          {channel.unread_count}
                        </span>
                      )}
                    </div>
                  </div>
                </button>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}

'use client'

import { useState, useEffect, useRef } from 'react'
import { useRouter } from 'next/navigation'
import { motion, AnimatePresence } from 'framer-motion'
import {
  Search,
  X,
  LayoutDashboard,
  FolderOpen,
  CheckSquare,
  FileText,
  Calendar,
  Users,
  ShieldCheck,
  Settings,
  Bot,
  Plus,
  LogOut,
  Building2,
  BookOpen,
  GitBranch,
  Receipt,
  Boxes,
  MessageSquare,
  BarChart3,
  Loader2,
} from 'lucide-react'
import { useAuthStore } from '@/store/authStore'
import { globalSearchApi } from '@/api/search'
import { SearchResult } from '@/types/search'

interface CommandItem {
  id: string
  title: string
  subtitle?: string
  category: 'Results' | 'Navigation' | 'Actions'
  icon: any
  action: () => void
  shortcut?: string
}

const getEntityIcon = (type: SearchResult['type']) => {
  switch (type) {
    case 'client':
      return Building2
    case 'project':
      return FolderOpen
    case 'task':
      return CheckSquare
    case 'employee':
      return Users
    case 'document':
      return FileText
    default:
      return Search
  }
}

export function CommandPalette() {
  const [isOpen, setIsOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [selectedIndex, setSelectedIndex] = useState(0)
  const [liveResults, setLiveResults] = useState<SearchResult[]>([])
  const [isSearching, setIsSearching] = useState(false)

  const router = useRouter()
  const clearAuth = useAuthStore((state) => state.clearAuth)
  const isAuthenticated = useAuthStore((state) => state.isAuthenticated)
  const previousFocusRef = useRef<HTMLElement | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  const staticCommands: CommandItem[] = [
    {
      id: 'act-ai-copilot',
      title: 'Open Executive AI Copilot',
      subtitle: 'Run Text-to-SQL & live database analysis',
      category: 'Actions',
      icon: Bot,
      shortcut: 'AI',
      action: () => {
        setIsOpen(false)
        router.push('/ai-assistant')
      },
    },
    {
      id: 'act-create-task',
      title: 'Tasks & Kanban',
      subtitle: 'Open sprint board & create tasks',
      category: 'Actions',
      icon: Plus,
      action: () => {
        setIsOpen(false)
        router.push('/tasks')
      },
    },
    {
      id: 'nav-dashboard',
      title: 'Dashboard Overview',
      subtitle: 'Executive metrics & Quick-Start Guide',
      category: 'Navigation',
      icon: LayoutDashboard,
      action: () => {
        setIsOpen(false)
        router.push('/dashboard')
      },
    },
    {
      id: 'nav-projects',
      title: 'Projects Workspace',
      subtitle: 'Active project boards & milestones',
      category: 'Navigation',
      icon: FolderOpen,
      action: () => {
        setIsOpen(false)
        router.push('/projects')
      },
    },
    {
      id: 'nav-clients',
      title: 'Clients & CRM',
      subtitle: 'Global client accounts & contacts',
      category: 'Navigation',
      icon: Building2,
      action: () => {
        setIsOpen(false)
        router.push('/clients')
      },
    },
    {
      id: 'nav-finance',
      title: 'Finance & Invoices',
      subtitle: 'Corporate billing & PDF ledger',
      category: 'Navigation',
      icon: Receipt,
      action: () => {
        setIsOpen(false)
        router.push('/finance')
      },
    },
    {
      id: 'nav-inventory',
      title: 'Inventory & SKUs',
      subtitle: 'Stock levels, POs & barcode scanner',
      category: 'Navigation',
      icon: Boxes,
      action: () => {
        setIsOpen(false)
        router.push('/inventory')
      },
    },
    {
      id: 'nav-kb',
      title: 'Knowledge Base & RAG Policies',
      subtitle: 'Search SOPs or index new policies',
      category: 'Navigation',
      icon: BookOpen,
      action: () => {
        setIsOpen(false)
        router.push('/knowledge-base')
      },
    },
    {
      id: 'nav-workflows',
      title: 'Automated Workflows',
      subtitle: 'Run event pipelines & execution logs',
      category: 'Navigation',
      icon: GitBranch,
      action: () => {
        setIsOpen(false)
        router.push('/workflows')
      },
    },
    {
      id: 'nav-chat',
      title: 'Team Chat (Live WebSockets)',
      subtitle: 'Real-time channels & direct messages',
      category: 'Navigation',
      icon: MessageSquare,
      action: () => {
        setIsOpen(false)
        router.push('/chat')
      },
    },
    {
      id: 'nav-analytics',
      title: 'Analytics & Telemetry',
      subtitle: 'Revenue, conversion & traffic sources',
      category: 'Navigation',
      icon: BarChart3,
      action: () => {
        setIsOpen(false)
        router.push('/analytics')
      },
    },
    {
      id: 'nav-calendar',
      title: 'Calendar & Meetings',
      subtitle: 'Executive schedules & deadlines',
      category: 'Navigation',
      icon: Calendar,
      action: () => {
        setIsOpen(false)
        router.push('/calendar')
      },
    },
    {
      id: 'nav-documents',
      title: 'Document Management',
      subtitle: 'Uploaded files & version history',
      category: 'Navigation',
      icon: FileText,
      action: () => {
        setIsOpen(false)
        router.push('/documents')
      },
    },
    {
      id: 'nav-employees',
      title: 'Employee Directory',
      subtitle: 'Organization members & teams',
      category: 'Navigation',
      icon: Users,
      action: () => {
        setIsOpen(false)
        router.push('/employees')
      },
    },
    {
      id: 'nav-roles',
      title: 'Roles & RBAC',
      subtitle: 'Permissions & simulator governance',
      category: 'Navigation',
      icon: ShieldCheck,
      action: () => {
        setIsOpen(false)
        router.push('/roles')
      },
    },
    {
      id: 'nav-settings',
      title: 'System Settings',
      subtitle: 'Platform & tenant configurations',
      category: 'Navigation',
      icon: Settings,
      action: () => {
        setIsOpen(false)
        router.push('/settings')
      },
    },
    {
      id: 'act-logout',
      title: 'Sign Out',
      subtitle: 'End current session safely',
      category: 'Actions',
      icon: LogOut,
      action: () => {
        setIsOpen(false)
        clearAuth()
        router.push('/login')
      },
    },
  ]

  useEffect(() => {
    const trimmed = query.trim()
    if (!isOpen || !isAuthenticated || trimmed.length < 2) {
      setLiveResults([])
      setIsSearching(false)
      return
    }

    let cancelled = false
    setIsSearching(true)
    const timer = setTimeout(async () => {
      try {
        const res = await globalSearchApi(trimmed)
        if (!cancelled) {
          setLiveResults(res.results || [])
        }
      } catch {
        if (!cancelled) setLiveResults([])
      } finally {
        if (!cancelled) setIsSearching(false)
      }
    }, 180)

    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [isOpen, isAuthenticated, query])

  const liveCommandItems: CommandItem[] = liveResults.map((res) => ({
    id: `live-${res.id}`,
    title: res.title,
    subtitle: res.subtitle,
    category: 'Results',
    icon: getEntityIcon(res.type),
    shortcut: res.type.toUpperCase(),
    action: () => {
      setIsOpen(false)
      router.push(res.url || '/dashboard')
    },
  }))

  const filteredStatic = staticCommands.filter((cmd) => {
    if (!query.trim()) return true
    const q = query.toLowerCase()
    return (
      cmd.title.toLowerCase().includes(q) ||
      (cmd.subtitle && cmd.subtitle.toLowerCase().includes(q)) ||
      cmd.category.toLowerCase().includes(q)
    )
  })

  const combinedItems = [...liveCommandItems, ...filteredStatic]

  const openPalette = () => {
    previousFocusRef.current = document.activeElement as HTMLElement
    setIsOpen(true)
    setQuery('')
    setSelectedIndex(0)
  }

  const closePalette = () => {
    setIsOpen(false)
    if (previousFocusRef.current) {
      previousFocusRef.current.focus()
    }
  }

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        if (isOpen) {
          closePalette()
        } else {
          openPalette()
        }
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [isOpen])

  useEffect(() => {
    ;(window as any).openCommandPalette = openPalette
    return () => {
      delete (window as any).openCommandPalette
    }
  }, [])

  const handleInputKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setSelectedIndex((prev) => (prev + 1) % Math.max(1, combinedItems.length))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setSelectedIndex((prev) => (prev - 1 + combinedItems.length) % Math.max(1, combinedItems.length))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      if (combinedItems[selectedIndex]) {
        combinedItems[selectedIndex].action()
      }
    } else if (e.key === 'Escape') {
      e.preventDefault()
      closePalette()
    }
  }

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.15 }}
            onClick={closePalette}
            className="fixed inset-0 z-50 bg-[#070B14]/80 backdrop-blur-sm"
          />

          <motion.div
            initial={{ opacity: 0, scale: 0.96, y: -10 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: -10 }}
            transition={{ duration: 0.15, ease: 'easeOut' }}
            className="fixed left-1/2 top-[15%] z-50 w-full max-w-xl -translate-x-1/2 overflow-hidden rounded-xl border border-[#1E2638] bg-[#0B1020] shadow-2xl text-[#F7F8FC]"
          >
            <div className="flex items-center gap-3 border-b border-[#1E2638] px-4 py-3 bg-[#070B14]">
              {isSearching ? (
                <Loader2 className="h-4 w-4 text-sky-400 animate-spin" />
              ) : (
                <Search className="h-4 w-4 text-[#737B8F]" />
              )}
              <input
                ref={inputRef}
                autoFocus
                type="text"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value)
                  setSelectedIndex(0)
                }}
                onKeyDown={handleInputKeyDown}
                placeholder="Search clients, projects, tasks, policies, or routes..."
                className="flex-1 bg-transparent text-sm text-[#F7F8FC] placeholder-[#737B8F] outline-none"
              />
              <button
                onClick={closePalette}
                className="rounded-md p-1 text-[#737B8F] hover:bg-[#1E2638] hover:text-[#F7F8FC] cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="max-h-[360px] overflow-y-auto p-2 space-y-1">
              {combinedItems.length === 0 ? (
                <div className="p-8 text-center text-xs text-[#737B8F]">
                  No matching workspace records or routes for &quot;{query}&quot;
                </div>
              ) : (
                combinedItems.map((item, idx) => {
                  const isSelected = idx === selectedIndex
                  const IconComp = item.icon
                  return (
                    <button
                      key={item.id}
                      onClick={item.action}
                      onMouseEnter={() => setSelectedIndex(idx)}
                      className={`w-full flex items-center justify-between rounded-lg px-3 py-2.5 text-left text-xs transition-colors cursor-pointer ${
                        isSelected
                          ? 'bg-[#5B5CE2]/20 text-[#F7F8FC] border border-[#5B5CE2]/30'
                          : 'text-[#A7AEC0] border border-transparent hover:bg-white/5'
                      }`}
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <IconComp className={`h-4 w-4 shrink-0 ${isSelected ? 'text-[#5B5CE2]' : 'text-[#737B8F]'}`} />
                        <div className="truncate">
                          <p className="font-medium text-[#F7F8FC]">{item.title}</p>
                          {item.subtitle && (
                            <p className="text-[11px] text-[#737B8F] truncate">{item.subtitle}</p>
                          )}
                        </div>
                      </div>

                      {item.shortcut && (
                        <kbd className="font-mono text-[10px] text-[#737B8F] border border-[#1E2638] bg-[#070B14] px-1.5 py-0.5 rounded shrink-0 ml-2">
                          {item.shortcut}
                        </kbd>
                      )}
                    </button>
                  )
                })
              )}
            </div>

            <div className="flex items-center justify-between border-t border-[#1E2638] bg-[#070B14] px-4 py-2 text-[11px] text-[#737B8F]">
              <div className="flex items-center gap-4">
                <span>↑↓ Navigate</span>
                <span>↵ Open</span>
              </div>
              <span>Esc Close</span>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  )
}

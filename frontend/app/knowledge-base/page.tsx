'use client'

import React, { useEffect, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  BookOpen,
  Search,
  Sparkles,
  CheckCircle2,
  Eye,
  X,
  Bot,
  Loader2,
  Plus,
} from 'lucide-react'
import { AppLayout } from '@/components/layout/app-layout'
import { getRagDocumentsApi, indexRagDocumentApi, RagDocument, searchRagApi } from '@/api/ai'
import { useToast } from '@/components/providers/toast-provider'

interface KnowledgeDoc extends RagDocument {
  matchScore?: number
}

export default function KnowledgeBasePage() {
  const [docs, setDocs] = useState<KnowledgeDoc[]>([])
  const [isLoadingDocs, setIsLoadingDocs] = useState(true)
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedCategory, setSelectedCategory] = useState<string>('ALL')
  const [activeDoc, setActiveDoc] = useState<KnowledgeDoc | null>(null)
  const [isAddOpen, setIsAddOpen] = useState(false)
  const [newTitle, setNewTitle] = useState('')
  const [newCategory, setNewCategory] = useState('Operations')
  const [newSummary, setNewSummary] = useState('')
  const [newContent, setNewContent] = useState('')
  const [isIndexing, setIsIndexing] = useState(false)
  const toast = useToast()

  // AI Q&A Chat Sandbox
  const [aiQuestion, setAiQuestion] = useState('')
  const [aiAnswer, setAiAnswer] = useState<string | null>(null)
  const [isAiThinking, setIsAiThinking] = useState(false)

  useEffect(() => {
    let active = true
    const fetchCorpus = async () => {
      setIsLoadingDocs(true)
      try {
        if (searchQuery.trim()) {
          const results = await searchRagApi(searchQuery.trim(), selectedCategory, 10)
          if (active) {
            setDocs(
              results.map((d) => ({
                ...d,
                matchScore: Math.min(99, Math.max(10, Math.round((d.relevance_score || 0.5) * 4))),
              }))
            )
          }
        } else {
          const corpus = await getRagDocumentsApi(selectedCategory)
          if (active) {
            setDocs(corpus.map((d) => ({ ...d, matchScore: 100 })))
          }
        }
      } catch (err) {
        console.error('Failed to load knowledge base documents:', err)
      } finally {
        if (active) setIsLoadingDocs(false)
      }
    }
    fetchCorpus()
    return () => {
      active = false
    }
  }, [searchQuery, selectedCategory])

  const handleSearch = (query: string) => {
    setSearchQuery(query)
  }

  const filteredDocs = docs

  const handleAskAI = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!aiQuestion.trim()) return
    setIsAiThinking(true)
    setAiAnswer(null)

    try {
      const results = await searchRagApi(aiQuestion.trim(), undefined, 3)
      if (!results || results.length === 0) {
        setAiAnswer('No matching internal policy documents were found in the RAG corpus.')
      } else {
        const top = results[0]
        const citations = results.map((r) => `${r.title} (${r.version || 'v1.0'})`).join(' • ')
        setAiAnswer(
          `[${top.title} — ${top.category}] ${top.summary}\n\n${top.content}\n\nSources: ${citations}`
        )
      }
    } catch (err: any) {
      setAiAnswer(`Unable to query RAG knowledge base: ${err?.message || 'Unknown error'}`)
    } finally {
      setIsAiThinking(false)
    }
  }

  return (
    <AppLayout>
      <div className="space-y-6 pb-12">
        {/* Header */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-sky-100 dark:border-sky-950 pb-5">
          <div className="flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-tr from-sky-500 to-blue-600 text-white shadow-md shadow-sky-500/20">
              <BookOpen size={24} />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-xl md:text-2xl font-bold text-slate-900 dark:text-white">
                  Enterprise Knowledge Base & Policy RAG
                </h1>
                <span className="rounded-full bg-emerald-50 dark:bg-emerald-950/80 px-2.5 py-0.5 text-[11px] font-bold text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
                  Semantic Embeddings Active
                </span>
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                Search internal corporate policies, compliance standards, and SOPs with instant AI synthesis.
              </p>
            </div>
          </div>

          <button
            type="button"
            suppressHydrationWarning
            onClick={() => setIsAddOpen(true)}
            className="flex items-center gap-1.5 rounded-xl bg-sky-600 px-4 py-2 text-xs font-bold text-white shadow-sm hover:bg-sky-700 transition-colors cursor-pointer"
          >
            <Plus size={14} />
            <span>Add Policy</span>
          </button>
        </div>

        {/* AI Semantic Ask Bar */}
        <div className="rounded-3xl border border-sky-200 dark:border-sky-900/80 bg-gradient-to-br from-sky-500/10 via-blue-500/5 to-transparent p-6 shadow-sm space-y-4">
          <div className="flex items-center gap-2 text-sky-700 dark:text-sky-300 font-bold text-xs uppercase tracking-wider">
            <Sparkles size={16} />
            <span>Ask BusinessOS AI Policy Assistant</span>
          </div>

          <form onSubmit={handleAskAI} className="flex gap-2">
            <input
              type="text"
              value={aiQuestion}
              onChange={(e) => setAiQuestion(e.target.value)}
              placeholder="e.g. What are our Net 30 payment terms and late fee surcharges?"
              className="flex-1 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#070D1E] px-4 py-3 text-xs text-slate-900 dark:text-slate-100 outline-none focus:border-sky-500 shadow-2xs"
            />
            <button
              type="submit"
              disabled={isAiThinking}
              className="flex items-center gap-2 rounded-2xl bg-sky-600 px-5 py-3 text-xs font-bold text-white hover:bg-sky-700 transition-colors shadow-md shadow-sky-500/20 cursor-pointer disabled:opacity-50"
            >
              <Bot size={15} />
              <span>{isAiThinking ? 'Analyzing...' : 'Ask AI'}</span>
            </button>
          </form>

          {aiAnswer && (
            <motion.div
              initial={{ opacity: 0, y: 5 }}
              animate={{ opacity: 1, y: 0 }}
              className="rounded-2xl border border-sky-200 dark:border-sky-800 bg-white/90 dark:bg-[#0B132B]/90 p-4 text-xs text-slate-700 dark:text-slate-300 leading-relaxed shadow-xs"
            >
              <div className="font-semibold text-slate-900 dark:text-white mb-1 flex items-center gap-2">
                <CheckCircle2 size={14} className="text-emerald-500" />
                <span>AI Policy Synthesis & Cited Sources</span>
              </div>
              <p className="whitespace-pre-wrap">{aiAnswer}</p>
            </motion.div>
          )}
        </div>

        {/* Search & Category Filter */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-2xl border border-sky-100 dark:border-sky-900/60 bg-white dark:bg-[#0B132B] p-4 shadow-xs">
          <div className="relative flex-1 max-w-md">
            <Search size={14} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => handleSearch(e.target.value)}
              placeholder="Search knowledge documents by keyword or topic..."
              className="w-full rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#070D1E] pl-9 pr-3.5 py-2 text-xs text-slate-900 dark:text-slate-100 outline-none focus:border-sky-500"
            />
          </div>

          <div className="flex items-center gap-1.5 overflow-x-auto text-xs">
            {['ALL', 'Security & Compliance', 'HR & People', 'Finance', 'Operations'].map((cat) => (
              <button
                key={cat}
                onClick={() => setSelectedCategory(cat)}
                className={`rounded-xl px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors cursor-pointer ${
                  selectedCategory === cat
                    ? 'bg-sky-600 text-white'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                {cat}
              </button>
            ))}
          </div>
        </div>

        {/* Document Grid */}
        {isLoadingDocs ? (
          <div className="flex items-center justify-center py-12 text-xs text-slate-400 gap-2">
            <Loader2 size={16} className="animate-spin text-sky-600" />
            <span>Querying RAG knowledge corpus...</span>
          </div>
        ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredDocs.map((doc) => (
            <div
              key={doc.id}
              className="group rounded-2xl border border-sky-100 dark:border-sky-900/60 bg-white dark:bg-[#0B132B] p-5 shadow-xs hover:border-sky-300 dark:hover:border-sky-700 transition-all flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="rounded-full bg-sky-50 dark:bg-sky-950/80 px-2.5 py-0.5 text-[10px] font-bold text-sky-700 dark:text-sky-300 border border-sky-200 dark:border-sky-800">
                    {doc.category}
                  </span>
                  {searchQuery && (
                    <span className="font-mono text-[10px] font-bold text-emerald-600">
                      {doc.matchScore}% Match
                    </span>
                  )}
                </div>

                <h3 className="text-sm font-bold text-slate-900 dark:text-white group-hover:text-sky-600 transition-colors">
                  {doc.title}
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-1.5 leading-relaxed">
                  {doc.summary}
                </p>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800/80 flex items-center justify-between text-xs">
                <span className="text-[10px] text-slate-400 font-mono">
                  {doc.version || 'v1.0'} • Updated {doc.updatedAt || 'Recent'}
                </span>

                <button
                  onClick={() => setActiveDoc(doc)}
                  className="flex items-center gap-1 font-bold text-sky-600 dark:text-sky-400 hover:text-sky-700 cursor-pointer"
                >
                  <Eye size={13} />
                  <span>Read Policy</span>
                </button>
              </div>
            </div>
          ))}
        </div>
        )}

        {/* Document Viewer Modal */}
        <AnimatePresence>
          {activeDoc && (
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm">
              <motion.div
                initial={{ opacity: 0, scale: 0.95, y: 15 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.95, y: 15 }}
                className="w-full max-w-2xl rounded-3xl border border-sky-100 dark:border-sky-900 bg-white dark:bg-[#0B132B] shadow-2xl p-6 space-y-4 max-h-[85vh] overflow-y-auto"
              >
                <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800">
                  <div>
                    <span className="text-[10px] font-bold uppercase tracking-wider text-sky-600">
                      {activeDoc.category} • {activeDoc.version}
                    </span>
                    <h3 className="text-base font-bold text-slate-900 dark:text-white mt-0.5">
                      {activeDoc.title}
                    </h3>
                  </div>
                  <button
                    onClick={() => setActiveDoc(null)}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
                  >
                    <X size={16} />
                  </button>
                </div>

                <div className="rounded-2xl bg-slate-50 dark:bg-[#070D1E] p-4 border border-slate-200 dark:border-slate-800 text-xs text-slate-700 dark:text-slate-300 font-mono whitespace-pre-wrap leading-relaxed">
                  {activeDoc.content}
                </div>

                <div className="flex justify-end pt-2">
                  <button
                    onClick={() => setActiveDoc(null)}
                    className="rounded-xl bg-sky-600 px-5 py-2 text-xs font-bold text-white hover:bg-sky-700 transition-colors cursor-pointer"
                  >
                    Close Policy Viewer
                  </button>
                </div>
              </motion.div>
            </div>
          )}

          {isAddOpen && (
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm">
              <motion.div
                initial={{ opacity: 0, scale: 0.95, y: 15 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.95, y: 15 }}
                className="w-full max-w-lg rounded-3xl border border-sky-100 dark:border-sky-900 bg-white dark:bg-[#0B132B] shadow-2xl p-6 space-y-4"
              >
                <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800">
                  <h3 className="text-base font-bold text-slate-900 dark:text-white">
                    Index New Enterprise Policy
                  </h3>
                  <button
                    type="button"
                    onClick={() => setIsAddOpen(false)}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 cursor-pointer"
                  >
                    <X size={16} />
                  </button>
                </div>

                <form
                  className="space-y-3"
                  onSubmit={async (e) => {
                    e.preventDefault()
                    if (!newTitle.trim() || !newContent.trim() || isIndexing) return
                    setIsIndexing(true)
                    try {
                      const created = await indexRagDocumentApi({
                        id: `kb_${Date.now().toString(36)}`,
                        title: newTitle.trim(),
                        category: newCategory,
                        summary: newSummary.trim() || undefined,
                        content: newContent.trim(),
                        tags: [newCategory.toLowerCase()],
                      })
                      setDocs((prev) => [{ ...created, matchScore: 100 }, ...prev])
                      toast.success(`Indexed "${created.title}" into Knowledge Base.`)
                      setNewTitle('')
                      setNewSummary('')
                      setNewContent('')
                      setIsAddOpen(false)
                    } catch (err: any) {
                      toast.error(err?.response?.data?.detail || err?.message || 'Failed to index document.')
                    } finally {
                      setIsIndexing(false)
                    }
                  }}
                >
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                      Policy Title
                    </label>
                    <input
                      type="text"
                      required
                      value={newTitle}
                      onChange={(e) => setNewTitle(e.target.value)}
                      placeholder="e.g. Vendor SLA & Incident Response Policy"
                      className="w-full rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#070D1E] px-3 py-2 text-xs outline-none focus:border-sky-500"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                      Category
                    </label>
                    <select
                      value={newCategory}
                      onChange={(e) => setNewCategory(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#070D1E] px-3 py-2 text-xs outline-none focus:border-sky-500"
                    >
                      <option value="Security & Compliance">Security & Compliance</option>
                      <option value="HR & People">HR & People</option>
                      <option value="Finance">Finance</option>
                      <option value="Operations">Operations</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                      Summary (Optional)
                    </label>
                    <input
                      type="text"
                      value={newSummary}
                      onChange={(e) => setNewSummary(e.target.value)}
                      placeholder="Short one-line overview..."
                      className="w-full rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#070D1E] px-3 py-2 text-xs outline-none focus:border-sky-500"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                      Full Policy Content
                    </label>
                    <textarea
                      required
                      rows={5}
                      value={newContent}
                      onChange={(e) => setNewContent(e.target.value)}
                      placeholder="Write SOP guidelines, SLA targets, or compliance procedures..."
                      className="w-full rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#070D1E] px-3 py-2 text-xs font-mono outline-none focus:border-sky-500"
                    />
                  </div>

                  <div className="flex justify-end gap-2 pt-2">
                    <button
                      type="button"
                      onClick={() => setIsAddOpen(false)}
                      className="rounded-xl border border-slate-200 dark:border-slate-800 px-4 py-2 text-xs font-semibold text-slate-600 dark:text-slate-300 cursor-pointer"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={isIndexing}
                      className="rounded-xl bg-sky-600 px-5 py-2 text-xs font-bold text-white hover:bg-sky-700 disabled:opacity-50 cursor-pointer"
                    >
                      {isIndexing ? 'Indexing...' : 'Save & Index'}
                    </button>
                  </div>
                </form>
              </motion.div>
            </div>
          )}
        </AnimatePresence>
      </div>
    </AppLayout>
  )
}

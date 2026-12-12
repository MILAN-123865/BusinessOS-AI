'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { CheckCircle2, Circle, Compass, ArrowRight, X, RotateCcw } from 'lucide-react'

const STORAGE_KEY = 'businessos-quickstart-progress-v1'
const DISMISSED_KEY = 'businessos-quickstart-dismissed-v1'

interface TourStep {
  id: string
  title: string
  description: string
  href: string
  cta: string
}

const TOUR_STEPS: TourStep[] = [
  {
    id: 'ai-sql',
    title: 'Query Live Data with AI Copilot',
    description: 'Run safe Text-to-SQL or ask for an executive revenue & task briefing.',
    href: '/ai-assistant',
    cta: 'Open Copilot',
  },
  {
    id: 'finance-invoice',
    title: 'Create & Print a PDF Invoice',
    description: 'Issue a corporate invoice and test the 1-click checkout simulator.',
    href: '/finance',
    cta: 'Open Finance',
  },
  {
    id: 'rbac-sandbox',
    title: 'Simulate Enterprise RBAC Personas',
    description: 'Switch roles across 17 permissions and verify 200 vs 403 policy gates.',
    href: '/rbac-simulator',
    cta: 'Open Sandbox',
  },
  {
    id: 'workflow-run',
    title: 'Execute an Automated Workflow',
    description: 'Trigger a workflow pipeline and inspect persisted execution logs.',
    href: '/workflows',
    cta: 'Open Workflows',
  },
]

export function QuickStartGuide() {
  const [completedIds, setCompletedIds] = useState<string[]>([])
  const [dismissed, setDismissed] = useState(false)
  const [hydrated, setHydrated] = useState(false)

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY)
      const isDismissed = window.localStorage.getItem(DISMISSED_KEY) === 'true'
      if (saved) setCompletedIds(JSON.parse(saved))
      setDismissed(isDismissed)
    } catch {
      // ignore storage errors
    } finally {
      setHydrated(true)
    }
  }, [])

  const toggleStep = (id: string) => {
    setCompletedIds((prev) => {
      const next = prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
      try {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
      } catch {
        // ignore
      }
      return next
    })
  }

  const handleDismiss = () => {
    setDismissed(true)
    try {
      window.localStorage.setItem(DISMISSED_KEY, 'true')
    } catch {
      // ignore
    }
  }

  const handleReset = () => {
    setCompletedIds([])
    setDismissed(false)
    try {
      window.localStorage.removeItem(STORAGE_KEY)
      window.localStorage.removeItem(DISMISSED_KEY)
    } catch {
      // ignore
    }
  }

  if (!hydrated) return null

  if (dismissed) {
    return (
      <div className="flex justify-end">
        <button
          type="button"
          onClick={handleReset}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-sky-600 hover:text-sky-700 cursor-pointer"
        >
          <RotateCcw size={12} />
          <span>Show Prototype Quick-Start Guide</span>
        </button>
      </div>
    )
  }

  const progressPct = Math.round((completedIds.length / TOUR_STEPS.length) * 100)

  return (
    <div className="rounded-2xl border border-sky-200 dark:border-sky-900/70 bg-gradient-to-br from-sky-50/90 via-white to-indigo-50/40 dark:from-[#0E1733] dark:via-[#0B132B] dark:to-[#0E1733] p-5 shadow-xs space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-sky-600 text-white shadow-xs">
            <Compass size={18} />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                Interactive Prototype Quick-Start Guide
              </h2>
              <span className="rounded-full bg-sky-100 dark:bg-sky-950 px-2 py-0.5 text-[10px] font-bold text-sky-700 dark:text-sky-300">
                {completedIds.length}/{TOUR_STEPS.length} Completed ({progressPct}%)
              </span>
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Walk through BusinessOS AI flagship workflows end-to-end.
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={handleDismiss}
          className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-600 cursor-pointer"
          title="Dismiss guide"
        >
          <X size={15} />
        </button>
      </div>

      <div className="h-1.5 w-full rounded-full bg-sky-100 dark:bg-slate-800 overflow-hidden">
        <div
          className="h-full bg-sky-600 transition-all duration-300"
          style={{ width: `${progressPct}%` }}
        />
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {TOUR_STEPS.map((step) => {
          const isDone = completedIds.includes(step.id)
          return (
            <div
              key={step.id}
              className={`rounded-xl border p-3.5 flex flex-col justify-between transition-all ${
                isDone
                  ? 'border-emerald-200 dark:border-emerald-800/70 bg-emerald-50/50 dark:bg-emerald-950/20'
                  : 'border-sky-100 dark:border-sky-900/60 bg-white dark:bg-[#0B132B]'
              }`}
            >
              <div className="space-y-1.5">
                <button
                  type="button"
                  onClick={() => toggleStep(step.id)}
                  className="flex items-start gap-2 text-left cursor-pointer group"
                >
                  {isDone ? (
                    <CheckCircle2 size={16} className="text-emerald-600 shrink-0 mt-0.5" />
                  ) : (
                    <Circle size={16} className="text-slate-300 group-hover:text-sky-500 shrink-0 mt-0.5" />
                  )}
                  <span
                    className={`text-xs font-bold leading-snug ${
                      isDone ? 'line-through text-slate-400' : 'text-slate-900 dark:text-white'
                    }`}
                  >
                    {step.title}
                  </span>
                </button>
                <p className="text-[11px] text-slate-500 dark:text-slate-400 pl-6 leading-relaxed">
                  {step.description}
                </p>
              </div>

              <div className="pt-3 pl-6">
                <Link
                  href={step.href}
                  onClick={() => {
                    if (!isDone) toggleStep(step.id)
                  }}
                  className="inline-flex items-center gap-1 text-[11px] font-bold text-sky-600 dark:text-sky-400 hover:text-sky-700"
                >
                  <span>{step.cta}</span>
                  <ArrowRight size={11} />
                </Link>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

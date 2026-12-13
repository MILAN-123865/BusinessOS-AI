'use client'

import { usePathname, useRouter } from 'next/navigation'
import { useEffect, useState } from 'react'
import { useAuthStore } from '@/store/authStore'

const PUBLIC_PATHS = ['/', '/landing', '/login', '/register', '/signup', '/forgot-password', '/reset-password']

export function AuthGuard({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, accessToken } = useAuthStore()
  const [hydrated, setHydrated] = useState(false)
  const router = useRouter()
  const pathname = usePathname()

  useEffect(() => {
    if (useAuthStore.persist.hasHydrated()) {
      setHydrated(true)
      return
    }
    const unsub = useAuthStore.persist.onFinishHydration(() => setHydrated(true))
    return unsub
  }, [])

  useEffect(() => {
    if (!hydrated || typeof window === 'undefined') return

    const isPublicPath = pathname ? PUBLIC_PATHS.includes(pathname) : false

    if (!isAuthenticated || !accessToken) {
      if (!isPublicPath) {
        router.replace('/login')
      }
    } else {
      if (pathname === '/login' || pathname === '/register') {
        router.replace('/dashboard')
      }
    }
  }, [hydrated, isAuthenticated, accessToken, pathname, router])

  return <>{children}</>
}

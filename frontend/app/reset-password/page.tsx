'use client'

import { Suspense, useState } from 'react'
import { motion } from 'framer-motion'
import Link from 'next/link'
import { useRouter, useSearchParams } from 'next/navigation'
import { Lock, ArrowRight, Loader2, ArrowLeft, CheckCircle2, AlertCircle } from 'lucide-react'
import { BusinessOSLogo } from '@/components/ui/business-os-logo'
import { resetPasswordApi } from '@/api/auth'

function ResetPasswordForm() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const token = searchParams?.get('token') || ''

  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [isSuccess, setIsSuccess] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)

    if (!token) {
      setError('Missing password reset token. Please request a new reset link.')
      return
    }
    if (password.length < 6) {
      setError('Password must be at least 6 characters long.')
      return
    }
    if (password !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }

    setIsLoading(true)
    try {
      await resetPasswordApi(token, password)
      setIsSuccess(true)
      setTimeout(() => {
        router.replace('/login')
      }, 1800)
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to reset password.')
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="bg-white/95 backdrop-blur-xl py-8 px-4 shadow-xl sm:rounded-2xl sm:px-10 border border-[#E0F2FE]">
      {isSuccess ? (
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="text-center space-y-4">
          <div className="w-16 h-16 bg-emerald-50 rounded-full flex items-center justify-center mx-auto mb-4 border border-emerald-200">
            <CheckCircle2 className="h-8 w-8 text-emerald-600" />
          </div>
          <h3 className="text-xl font-semibold text-[#0F172A]">Password Updated</h3>
          <p className="text-[#64748B] text-sm">
            Your password has been reset successfully. Redirecting to sign in...
          </p>
          <div className="pt-4">
            <Link href="/login" className="text-sm font-semibold text-[#0284C7] hover:text-[#0369A1] inline-flex items-center">
              <ArrowLeft className="h-4 w-4 mr-2" />
              Go to sign in
            </Link>
          </div>
        </motion.div>
      ) : (
        <form className="space-y-5" onSubmit={handleSubmit}>
          <p className="text-sm text-[#64748B] text-center">
            Enter a new password for your BusinessOS workspace account.
          </p>

          {error && (
            <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div>
            <label className="block text-sm font-semibold text-[#334155]">New password</label>
            <div className="mt-2 relative rounded-md shadow-sm">
              <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                <Lock className="h-5 w-5 text-[#94A3B8]" />
              </div>
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="block w-full pl-10 bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg py-2.5 text-[#0F172A] placeholder-[#94A3B8] focus:ring-2 focus:ring-[#0284C7] focus:border-[#0284C7] focus:bg-white sm:text-sm transition-all shadow-sm"
                placeholder="••••••••"
              />
            </div>
          </div>

          <div>
            <label className="block text-sm font-semibold text-[#334155]">Confirm new password</label>
            <div className="mt-2 relative rounded-md shadow-sm">
              <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                <Lock className="h-5 w-5 text-[#94A3B8]" />
              </div>
              <input
                type="password"
                required
                minLength={6}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="block w-full pl-10 bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg py-2.5 text-[#0F172A] placeholder-[#94A3B8] focus:ring-2 focus:ring-[#0284C7] focus:border-[#0284C7] focus:bg-white sm:text-sm transition-all shadow-sm"
                placeholder="••••••••"
              />
            </div>
          </div>

          <button
            type="submit"
            suppressHydrationWarning
            disabled={isLoading}
            className="group relative flex w-full justify-center rounded-lg bg-[#0284C7] hover:bg-[#0369A1] px-4 py-2.5 text-sm font-semibold text-white shadow-md hover:shadow-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7] focus:ring-offset-2 disabled:opacity-70 disabled:cursor-not-allowed transition-all cursor-pointer"
          >
            {isLoading ? (
              <Loader2 className="h-5 w-5 animate-spin" />
            ) : (
              <>
                Update Password
                <ArrowRight className="ml-2 h-5 w-5 opacity-80 group-hover:opacity-100 group-hover:translate-x-1 transition-all" />
              </>
            )}
          </button>

          <div className="pt-2 text-center">
            <Link href="/login" className="text-sm font-semibold text-[#0284C7] hover:text-[#0369A1] transition-colors inline-flex items-center">
              <ArrowLeft className="h-4 w-4 mr-2" />
              Back to sign in
            </Link>
          </div>
        </form>
      )}
    </div>
  )
}

export default function ResetPasswordPage() {
  return (
    <div className="min-h-screen bg-[#F0F7FF] flex flex-col justify-center py-12 sm:px-6 lg:px-8 relative overflow-hidden">
      <div className="absolute top-0 right-1/4 w-96 h-96 bg-[#BAE6FD]/40 rounded-full blur-3xl opacity-60 pointer-events-none" />
      <div className="absolute bottom-0 left-1/4 w-96 h-96 bg-[#E0F2FE]/60 rounded-full blur-3xl opacity-60 pointer-events-none" />

      <div className="sm:mx-auto sm:w-full sm:max-w-md z-10">
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          className="flex justify-center items-center gap-2 mb-6"
        >
          <BusinessOSLogo size={36} showWordmark={true} variant="light" />
        </motion.div>
        <h2 className="text-center text-2xl font-bold tracking-tight text-[#0F172A]">
          Set a new password
        </h2>
      </div>

      <motion.div
        initial={{ opacity: 0, scale: 0.95 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ delay: 0.1 }}
        className="mt-8 sm:mx-auto sm:w-full sm:max-w-md z-10"
      >
        <Suspense fallback={<div className="p-8 text-center text-sm text-[#64748B]">Loading...</div>}>
          <ResetPasswordForm />
        </Suspense>
      </motion.div>
    </div>
  )
}

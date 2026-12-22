'use client'

import { z } from 'zod'
import { FormEvent, useState } from 'react'
import { useRouter } from 'next/navigation'
import { useQueryClient } from '@tanstack/react-query'
import {
  ArrowRight,
  Eye,
  EyeOff,
  GraduationCap,
  Lock,
  Mail,
  Settings,
  Store,
  UtensilsCrossed,
} from 'lucide-react'
import { BackendHealthBadge } from '@/components/common/BackendHealthBadge'
import { ErrorState } from '@/components/common/ErrorState'
import {
  authApi,
  ApiError,
  clearRestaurantQueries,
  clearSlotQueries,
} from '@/services/api/client'
import { roleHome, useAuthStore } from '@/store/useAuthStore'

const loginSchema = z.object({
  email: z.email(),
  password: z.string().min(1),
})

const demoAccounts = [
  { role: 'Student', email: 'student.north@campusbite.local', Icon: GraduationCap },
  { role: 'Student 2', email: 'student2.north@campusbite.local', Icon: GraduationCap },
  { role: 'Restaurant', email: 'restaurant.north@campusbite.local', Icon: Store },
  { role: 'Operations', email: 'operations@campusbite.local', Icon: Settings },
]
const developmentDemoPassword = 'CampusBite-Demo-Only-2026!'

export default function LoginPage() {
  const router = useRouter()
  const queryClient = useQueryClient()
  const setSession = useAuthStore((state) => state.setSession)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    const parsed = loginSchema.safeParse({ email: email.trim(), password })
    if (!parsed.success) {
      setError('Enter a valid email address and password.')
      return
    }

    setSubmitting(true)
    try {
      const token = await authApi.login(parsed.data)
      const user = await authApi.me(token.access_token)
      clearRestaurantQueries(queryClient)
      clearSlotQueries(queryClient)
      setSession(token.access_token, user)
      router.replace(roleHome[user.role])
    } catch (reason) {
      setError(
        reason instanceof ApiError && typeof reason.detail === 'string'
          ? reason.detail
          : 'Unable to sign in. Check your connection and try again.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="grid min-h-screen place-items-center bg-gradient-to-br from-[#eef7f2] via-[#f8fbf9] to-[#e6f4ec] px-4 py-10">
      <div className="grid w-full max-w-4xl overflow-hidden rounded-[2rem] border border-emerald-950/10 bg-white shadow-xl md:grid-cols-2">
        {/* Left brand panel */}
        <section className="relative hidden md:block bg-[#125d42]">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            alt="CampusBite - Your Campus Food Partner"
            className="h-full w-full object-cover"
            src="/images/login-hero.jpg"
          />
        </section>

        {/* Right sign-in panel */}
        <section className="flex flex-col justify-between p-8 sm:p-10">
          <div>
            <div className="flex justify-end">
              <BackendHealthBadge />
            </div>

            <h2 className="mt-4 text-2xl font-bold tracking-tight text-slate-900">Sign in</h2>
            <p className="mt-1.5 text-sm text-slate-500">
              Use your CampusBite account to open your workspace.
            </p>

            {error ? (
              <div className="mt-4">
                <ErrorState message={error} />
              </div>
            ) : null}

            <form className="mt-6 space-y-4" onSubmit={submit}>
              <div className="relative">
                <Mail
                  aria-hidden="true"
                  className="pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 text-[#125d42]"
                />
                <input
                  aria-label="Email"
                  autoComplete="email"
                  className="w-full rounded-full border border-slate-200 bg-slate-50/70 py-3 pl-11 pr-4 text-sm text-slate-900 outline-none transition focus:border-[#125d42] focus:bg-white"
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="Email"
                  type="email"
                  value={email}
                />
              </div>

              <div className="relative">
                <Lock
                  aria-hidden="true"
                  className="pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 text-[#125d42]"
                />
                <input
                  aria-label="Password"
                  autoComplete="current-password"
                  className="w-full rounded-full border border-slate-200 bg-slate-50/70 py-3 pl-11 pr-11 text-sm text-slate-900 outline-none transition focus:border-[#125d42] focus:bg-white"
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder="Password"
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                />
                <button
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                  onClick={() => setShowPassword((prev) => !prev)}
                  type="button"
                >
                  {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                </button>
              </div>

              <button
                className="flex w-full items-center justify-center gap-2 rounded-full bg-[#125d42] px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-[#0e4d37] disabled:cursor-not-allowed disabled:opacity-60"
                disabled={submitting}
                type="submit"
              >
                {submitting ? 'Signing in…' : 'Continue'}
                <ArrowRight aria-hidden="true" className="size-4" />
              </button>
            </form>
          </div>

          <div className="mt-8">
            <div className="relative flex items-center justify-center">
              <div className="h-px w-full bg-slate-200" />
              <span className="shrink-0 bg-white px-3 text-[11px] font-semibold tracking-wider text-slate-400">
                DEVELOPMENT DEMO ACCOUNTS
              </span>
              <div className="h-px w-full bg-slate-200" />
            </div>

            <div className="mt-4 flex flex-wrap justify-center gap-2">
              {demoAccounts.map(({ role, email: demoEmail, Icon }) => (
                <button
                  key={role}
                  className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 transition hover:border-[#125d42] hover:text-[#125d42]"
                  onClick={() => {
                    setEmail(demoEmail)
                    setPassword(developmentDemoPassword)
                    setError(null)
                  }}
                  type="button"
                >
                  <Icon aria-hidden="true" className="size-3.5 text-[#125d42]" />
                  Fill {role}
                </button>
              ))}
            </div>
          </div>
        </section>
      </div>
    </main>
  )
}

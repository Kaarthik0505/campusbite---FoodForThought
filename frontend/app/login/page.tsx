'use client'

import { z } from 'zod'
import { FormEvent, useState } from 'react'
import { useRouter } from 'next/navigation'
import { useQueryClient } from '@tanstack/react-query'
import { UtensilsCrossed } from 'lucide-react'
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
  { role: 'Student', email: 'student.north@campusbite.local' },
  { role: 'Restaurant', email: 'restaurant.north@campusbite.local' },
  { role: 'Operations', email: 'operations@campusbite.local' },
]
const developmentDemoPassword = 'CampusBite-Demo-Only-2026!'

export default function LoginPage() {
  const router = useRouter()
  const queryClient = useQueryClient()
  const setSession = useAuthStore((state) => state.setSession)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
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
    <main className="grid min-h-screen place-items-center px-4 py-10">
      <section className="w-full max-w-md rounded-3xl border border-border bg-card p-7 shadow-sm sm:p-9">
        <div className="mb-7 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <span className="grid size-11 place-items-center rounded-2xl bg-primary text-primary-foreground">
              <UtensilsCrossed aria-hidden="true" className="size-5" />
            </span>
            <div>
              <h1 className="text-xl font-bold tracking-tight">CampusBite</h1>
              <p className="text-sm text-muted">Campus pickup, coordinated</p>
            </div>
          </div>
          <BackendHealthBadge />
        </div>

        <h2 className="text-2xl font-semibold">Sign in</h2>
        <p className="mt-2 text-sm leading-6 text-muted">
          Use your CampusBite account to open your workspace.
        </p>

        {error ? <div className="mt-5"><ErrorState message={error} /></div> : null}

        <form className="mt-6 space-y-4" onSubmit={submit}>
          <label className="block space-y-1.5 text-sm font-medium">
            Email
            <input
              autoComplete="username"
              className="w-full rounded-xl border border-border bg-white px-3.5 py-3 outline-none transition focus:border-primary focus:ring-2 focus:ring-primary/15"
              onChange={(event) => setEmail(event.target.value)}
              required
              type="email"
              value={email}
            />
          </label>
          <label className="block space-y-1.5 text-sm font-medium">
            Password
            <input
              autoComplete="current-password"
              className="w-full rounded-xl border border-border bg-white px-3.5 py-3 outline-none transition focus:border-primary focus:ring-2 focus:ring-primary/15"
              onChange={(event) => setPassword(event.target.value)}
              required
              type="password"
              value={password}
            />
          </label>
          <button
            className="w-full rounded-xl bg-primary px-4 py-3 font-semibold text-primary-foreground transition hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-60"
            disabled={submitting}
            type="submit"
          >
            {submitting ? 'Signing in...' : 'Continue'}
          </button>
        </form>

        {process.env.NODE_ENV === 'development' ? (
          <div className="mt-7 border-t border-border pt-5">
            <p className="text-xs font-semibold uppercase tracking-wide text-muted">
              Development demo accounts
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              {demoAccounts.map((account) => (
                <button
                  className="rounded-full border border-border px-3 py-1.5 text-xs font-medium hover:bg-background"
                  key={account.role}
                  onClick={() => {
                    setEmail(account.email)
                    setPassword(developmentDemoPassword)
                  }}
                  type="button"
                >
                  Fill {account.role}
                </button>
              ))}
            </div>
          </div>
        ) : null}
      </section>
    </main>
  )
}

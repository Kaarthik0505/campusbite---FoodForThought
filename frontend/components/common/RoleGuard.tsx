'use client'

import { useEffect, useState, type ReactNode } from 'react'
import { useRouter } from 'next/navigation'
import type { Role } from '@/types/api'
import { LoadingState } from '@/components/common/LoadingState'
import { authApi } from '@/services/api/client'
import { roleHome, useAuthStore } from '@/store/useAuthStore'

export function RoleGuard({
  role,
  children,
}: Readonly<{ role: Role; children: ReactNode }>) {
  const router = useRouter()
  const { accessToken, user, hydrated, setSession, clearSession } = useAuthStore()
  const [ready, setReady] = useState(false)

  useEffect(() => {
    if (!hydrated) return
    if (!accessToken) {
      router.replace('/login')
      return
    }

    let active = true
    const verify = async () => {
      try {
        const currentUser = user ?? (await authApi.me(accessToken))
        if (!active) return
        if (!user) setSession(accessToken, currentUser)
        if (currentUser.role !== role) {
          router.replace(roleHome[currentUser.role])
          return
        }
        setReady(true)
      } catch {
        if (!active) return
        clearSession()
        router.replace('/login')
      }
    }
    void verify()
    return () => {
      active = false
    }
  }, [accessToken, clearSession, hydrated, role, router, setSession, user])

  if (!hydrated || !ready) return <LoadingState label="Checking your workspace access…" />
  return <>{children}</>
}

'use client'

import { useEffect, useState, type ReactNode } from 'react'
import { useRouter } from 'next/navigation'
import { useQueryClient } from '@tanstack/react-query'
import type { Role } from '@/types/api'
import { LoadingState } from '@/components/common/LoadingState'
import { authApi, clearRestaurantQueries } from '@/services/api/client'
import { roleHome, useAuthStore } from '@/store/useAuthStore'

export function RoleGuard({
  role,
  children,
}: Readonly<{ role: Role; children: ReactNode }>) {
  const router = useRouter()
  const queryClient = useQueryClient()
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
        if (!user) {
          clearRestaurantQueries(queryClient)
          setSession(accessToken, currentUser)
        }
        if (currentUser.role !== role) {
          router.replace(roleHome[currentUser.role])
          return
        }
        setReady(true)
      } catch {
        if (!active) return
        clearRestaurantQueries(queryClient)
        clearSession()
        router.replace('/login')
      }
    }
    void verify()
    return () => {
      active = false
    }
  }, [accessToken, clearSession, hydrated, queryClient, role, router, setSession, user])

  if (!hydrated || !ready) return <LoadingState label="Checking your workspace access…" />
  return <>{children}</>
}

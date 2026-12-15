'use client'

import { useEffect } from 'react'
import { useRouter } from 'next/navigation'
import { LoadingState } from '@/components/common/LoadingState'
import { authApi } from '@/services/api/client'
import { roleHome, useAuthStore } from '@/store/useAuthStore'

export default function HomePage() {
  const router = useRouter()
  const { accessToken, user, hydrated, setSession, clearSession } = useAuthStore()

  useEffect(() => {
    if (!hydrated) return
    if (!accessToken) {
      router.replace('/login')
      return
    }
    if (user) {
      router.replace(roleHome[user.role])
      return
    }
    void authApi
      .me(accessToken)
      .then((currentUser) => {
        setSession(accessToken, currentUser)
        router.replace(roleHome[currentUser.role])
      })
      .catch(() => {
        clearSession()
        router.replace('/login')
      })
  }, [accessToken, clearSession, hydrated, router, setSession, user])

  return <LoadingState label="Opening your CampusBite workspace..." />
}

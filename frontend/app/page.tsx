'use client'

import { useEffect } from 'react'
import { useRouter } from 'next/navigation'
import { useQueryClient } from '@tanstack/react-query'
import { LoadingState } from '@/components/common/LoadingState'
import { authApi, clearRestaurantQueries } from '@/services/api/client'
import { roleHome, useAuthStore } from '@/store/useAuthStore'

export default function HomePage() {
  const router = useRouter()
  const queryClient = useQueryClient()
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
        clearRestaurantQueries(queryClient)
        setSession(accessToken, currentUser)
        router.replace(roleHome[currentUser.role])
      })
      .catch(() => {
        clearRestaurantQueries(queryClient)
        clearSession()
        router.replace('/login')
      })
  }, [accessToken, clearSession, hydrated, queryClient, router, setSession, user])

  return <LoadingState label="Opening your CampusBite workspace..." />
}

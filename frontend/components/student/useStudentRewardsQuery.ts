'use client'

import { useQuery } from '@tanstack/react-query'
import { rewardQueryKeys, rewardsApi } from '@/services/api/client'
import { useAuthStore } from '@/store/useAuthStore'

export function useStudentRewardsQuery() {
  const user = useAuthStore((state) => state.user)
  const accessToken = useAuthStore((state) => state.accessToken)

  return useQuery({
    queryKey: rewardQueryKeys.me(user?.id ?? null),
    queryFn: () => {
      if (!accessToken) throw new Error('Sign in to view student rewards.')
      return rewardsApi.me(accessToken)
    },
    enabled: Boolean(accessToken && user?.role === 'STUDENT'),
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
  })
}

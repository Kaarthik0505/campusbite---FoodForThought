'use client'

import { usePathname, useRouter } from 'next/navigation'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronRight, LogOut, MapPin } from 'lucide-react'
import {
  clearOrderQueries,
  clearRewardQueries,
  clearRestaurantQueries,
  clearSlotQueries,
  healthQuery,
  restaurantQueryKeys,
  restaurantsApi,
} from '@/services/api/client'
import { clearUserCartSpecialInstructions } from '@/components/student/cartSpecialInstructions'
import { useAuthStore } from '@/store/useAuthStore'
import { useCartStore } from '@/store/useCartStore'

export function StudentTopBar() {
  const router = useRouter()
  const pathname = usePathname()
  const queryClient = useQueryClient()
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const clearSession = useAuthStore((state) => state.clearSession)
  const clearCart = useCartStore((state) => state.clearCart)

  const restaurantsQuery = useQuery({
    queryKey: restaurantQueryKeys.list(user?.id),
    queryFn: () => {
      if (!accessToken) throw new Error('Sign in to view your pickup point.')
      return restaurantsApi.list(accessToken)
    },
    enabled: Boolean(
      accessToken && user?.role === 'STUDENT' && pathname !== '/student/home',
    ),
  })
  const healthQueryResult = useQuery({
    queryKey: ['backend', 'health'],
    queryFn: healthQuery,
    refetchInterval: 15_000,
    retry: 1,
  })

  const matchingRestaurant =
    restaurantsQuery.data?.find((restaurant) => restaurant.campus_id === user?.campus_id) ??
    restaurantsQuery.data?.[0]
  const pickupPointName =
    matchingRestaurant?.pickup_point_name?.trim() || 'Campus pickup point'
  const campusName = matchingRestaurant?.campus_name?.trim() || 'CampusBite'
  const healthy =
    healthQueryResult.data?.status === 'ok' &&
    healthQueryResult.data.database === 'ok'

  const signOut = () => {
    if (user) clearUserCartSpecialInstructions(user.id)
    clearRestaurantQueries(queryClient)
    clearSlotQueries(queryClient)
    clearOrderQueries(queryClient)
    clearRewardQueries(queryClient)
    clearCart()
    clearSession()
    router.replace('/login')
  }

  if (pathname === '/student/home') return null

  return (
    <header className="sticky top-0 z-30 border-b border-[#F2D1C4] bg-white/95 px-4 py-3 backdrop-blur">
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0">
          <span className="flex items-center gap-1 text-sm font-extrabold text-[#110500]">
            {campusName}
            <ChevronRight aria-hidden="true" className="size-4 text-[#FE5300]" />
          </span>
          <span className="mt-0.5 flex min-w-0 items-center gap-1 text-xs text-[#635B56]">
            <MapPin aria-hidden="true" className="size-3.5 shrink-0 text-[#FE5300]" />
            <span className="truncate">{pickupPointName}</span>
          </span>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <span
            aria-label={healthy ? 'Backend online' : 'Backend unavailable'}
            className={`size-2 rounded-full ${
              healthQueryResult.isPending
                ? 'bg-[#81736D]'
                : healthy
                  ? 'bg-[#16A34A]'
                  : 'bg-red-500'
            }`}
            role="status"
            title={healthy ? 'Backend online' : 'Backend unavailable'}
          />
          <button
            className="inline-flex size-9 items-center justify-center rounded-full border border-[#F2D1C4] bg-white text-[#110500]"
            onClick={signOut}
            title="Sign out"
            type="button"
          >
            <LogOut aria-hidden="true" className="size-4" />
            <span className="sr-only">Sign out</span>
          </button>
        </div>
      </div>
    </header>
  )
}

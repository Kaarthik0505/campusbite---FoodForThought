'use client'

import { useParams } from 'next/navigation'
import { useQuery } from '@tanstack/react-query'
import { useAuthStore } from '@/store/useAuthStore'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { ApiError } from '@/services/api/client'
import {
  studentApi,
  studentQueryKeys,
} from '@/services/api/student'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'
import type { Role, MenuItem, Restaurant } from '@/types/api'

export default function RestaurantDetailPage() {
  const params = useParams<{ restaurantId: string }>()
  const restaurantId = Number(params.restaurantId)
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)

  const restaurantQuery = useQuery({
    queryKey: studentQueryKeys.restaurant(restaurantId),
    queryFn: () => studentApi.getRestaurant(accessToken as string, restaurantId),
    enabled: Boolean(accessToken),
  })

  const menuQuery = useQuery({
    queryKey: studentQueryKeys.menu(restaurantId),
    queryFn: () => studentApi.getMenu(accessToken as string, restaurantId),
    enabled: Boolean(accessToken) && !!restaurantQuery.data,
  })

  const error = restaurantQuery.error ?? menuQuery.error
  const errorMessage =
    error instanceof ApiError && typeof error.detail === 'string'
      ? error.detail
      : error
        ? 'Unable to load restaurant.'
        : null

  if (errorMessage) return <ErrorState message={errorMessage} />
  if (restaurantQuery.isLoading || menuQuery.isLoading)
    return <LoadingState label="Loading restaurant…" />
  if (!restaurantQuery.data || !menuQuery.data) return null

  const restaurant: Restaurant = restaurantQuery.data
  const menu: MenuItem[] = menuQuery.data

  return (
    <WorkspaceShell role={user?.role as Role}>
      <div className="space-y-6">
        <div>
          <p className="text-sm font-medium text-primary">Student workspace</p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight">
            {restaurant.name}
          </h1>
          <p className="mt-2 text-sm leading-6 text-muted">
            {restaurant.cuisine_type} &bull; Delivery fee:{' '}
            {restaurant.base_delivery_fee}
          </p>
        </div>

        <section>
          <h2 className="text-lg font-semibold">Menu</h2>
          {menu.length === 0 ? (
            <EmptyState
              title="No available items"
              description="This restaurant has no available menu items right now."
            />
          ) : (
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {menu.map((item: MenuItem) => (
                <li
                  key={item.id}
                  className="rounded-xl border border-border bg-card p-4"
                >
                  <h3 className="font-semibold">{item.name}</h3>
                  {item.description && (
                    <p className="mt-1 text-sm text-muted">{item.description}</p>
                  )}
                  <p className="mt-2 text-sm font-medium">{item.price}</p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </WorkspaceShell>
  )
}

'use client'

import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { useAuthStore } from '@/store/useAuthStore'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { ApiError } from '@/services/api/client'
import { studentApi, studentQueryKeys } from '@/services/api/student'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'
import type { Role, Restaurant } from '@/types/api'

export default function RestaurantsPage() {
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)

  const query = useQuery({
    queryKey: studentQueryKeys.restaurants,
    queryFn: () => studentApi.listRestaurants(accessToken as string),
    enabled: Boolean(accessToken),
  })

  const error = query.error
  const errorMessage =
    error instanceof ApiError && typeof error.detail === 'string'
      ? error.detail
      : error
        ? 'Unable to load restaurants.'
        : null

  if (errorMessage) return <ErrorState message={errorMessage} />
  if (query.isLoading || !query.data) return <LoadingState label="Loading restaurants…" />

  return (
    <WorkspaceShell role={user?.role as Role}>
      <div className="space-y-6">
        <div>
          <p className="text-sm font-medium text-primary">Student workspace</p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight">Restaurants</h1>
          <p className="mt-2 text-sm leading-6 text-muted">
            Browse active restaurants on your campus.
          </p>
        </div>

        <section>
          <h2 className="text-lg font-semibold">Available restaurants</h2>
          {query.data.length === 0 ? (
            <EmptyState
              title="No restaurants"
              description="There are no active restaurants on your campus yet."
            />
          ) : (
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {query.data.map((restaurant: Restaurant) => (
                <li key={restaurant.id} className="rounded-xl border border-border bg-card p-4">
                  <Link
                    className="block"
                    href={`/student/restaurants/${restaurant.id}`}
                  >
                    <h3 className="font-semibold">{restaurant.name}</h3>
                    <p className="text-xs text-muted">
                      {restaurant.cuisine_type}
                    </p>
                    <p className="mt-1 text-sm font-medium">
                      Delivery fee: {restaurant.base_delivery_fee}
                    </p>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </WorkspaceShell>
  )
}

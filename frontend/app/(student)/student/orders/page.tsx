'use client'

import { useCallback, useEffect } from 'react'
import Link from 'next/link'
import { ArrowRight, ChevronRight, UtensilsCrossed } from 'lucide-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
import {
  orderQueryKeys,
  ordersApi,
  restaurantQueryKeys,
  restaurantsApi,
} from '@/services/api/client'
import { useCampusBiteWebSocket } from '@/services/websocket/client'
import { useAuthStore } from '@/store/useAuthStore'
import {
  studentOrderTrackingEventTypes,
  type CampusBiteEvent,
} from '@/types/websocket'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
})

export default function StudentOrdersPage() {
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const userId = user?.id ?? null
  const campusId = user?.campus_id ?? null
  const queryClient = useQueryClient()
  const ordersQuery = useQuery({
    queryKey: orderQueryKeys.list(userId),
    queryFn: () => ordersApi.list(accessToken ?? '', { limit: 50 }),
    enabled: Boolean(accessToken && user?.role === 'STUDENT'),
  })
  const restaurantsQuery = useQuery({
    queryKey: restaurantQueryKeys.list(userId),
    queryFn: () => restaurantsApi.list(accessToken ?? ''),
    enabled: Boolean(accessToken && user?.role === 'STUDENT'),
  })
  const handleSocketEvent = useCallback(
    (event: CampusBiteEvent) => {
      if (!studentOrderTrackingEventTypes.has(event.event_type)) return
      void queryClient.invalidateQueries({ queryKey: orderQueryKeys.list(userId) })
    },
    [queryClient, userId],
  )
  const { status: socketStatus, subscribe } = useCampusBiteWebSocket(handleSocketEvent)

  useEffect(() => {
    if (socketStatus !== 'connected' || user?.role !== 'STUDENT') return
    if (campusId !== null) {
      subscribe({ action: 'subscribe', scope: 'campus', entity_id: campusId })
    }
    void queryClient.invalidateQueries({ queryKey: orderQueryKeys.list(userId) })
  }, [campusId, queryClient, socketStatus, subscribe, user?.role, userId])

  useEffect(() => {
    if (socketStatus !== 'connected') return
    for (const order of ordersQuery.data ?? []) {
      subscribe({ action: 'subscribe', scope: 'order', entity_id: order.id })
      if (order.batch_id !== null) {
        subscribe({ action: 'subscribe', scope: 'batch', entity_id: order.batch_id })
      }
    }
  }, [ordersQuery.data, socketStatus, subscribe])

  if (ordersQuery.isLoading) return <LoadingState label="Loading your orders..." />
  if (ordersQuery.isError) {
    return (
      <div className="space-y-4">
        <ErrorState message="We couldn't load your orders. Please try again." />
        <button
          className="rounded-full border border-border bg-card px-4 py-2 text-sm font-semibold"
          onClick={() => void ordersQuery.refetch()}
          type="button"
        >
          Try again
        </button>
      </div>
    )
  }

  const orders = ordersQuery.data ?? []
  const restaurantNames = new Map(
    (restaurantsQuery.data ?? []).map((restaurant) => [restaurant.id, restaurant.name]),
  )

  return (
    <div className="space-y-7">
      <section>
        <p className="text-xs font-bold uppercase tracking-[0.12em] text-swiggy-orange">
          Your food, your order
        </p>
        <h1 className="mt-1 text-2xl font-extrabold tracking-tight text-swiggy-ink">My orders</h1>
        <p className="mt-2 text-sm text-swiggy-muted">
          Each order and its item choices remain individually attributable to you.
        </p>
      </section>
      {orders.length === 0 ? (
        <section className="rounded-2xl border border-swiggy-border bg-white p-6 text-center shadow-[0_2px_8px_rgba(2,6,12,0.06)]">
          <div className="mx-auto grid size-14 place-items-center rounded-full bg-swiggy-orange-soft">
            <UtensilsCrossed aria-hidden="true" className="size-6 text-swiggy-orange" />
          </div>
          <h2 className="mt-4 text-lg font-extrabold text-swiggy-ink">No orders yet</h2>
          <p className="mt-2 text-sm text-swiggy-muted">
            Find something delicious from a participating campus outlet.
          </p>
          <Link
            className="mt-5 inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-swiggy-orange px-5 py-3 text-sm font-extrabold text-white transition hover:bg-swiggy-orange/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
            href="/student/home"
          >
            Explore Campus Outlets
            <ArrowRight aria-hidden="true" className="size-4" />
          </Link>
        </section>
      ) : (
        <div className="space-y-3">
          {orders.map((order) => {
            const itemCount = order.items.reduce((count, item) => count + item.quantity, 0)
            return (
              <Link
                className="block rounded-2xl border border-swiggy-border bg-white p-4 shadow-[0_2px_8px_rgba(2,6,12,0.06)] transition hover:border-swiggy-orange/40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
                href={`/student/orders/${order.id}`}
                key={order.id}
              >
                <div className="flex items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <h2 className="truncate font-extrabold text-swiggy-ink">
                          {restaurantNames.get(order.restaurant_id) ??
                            `Restaurant #${order.restaurant_id}`}
                        </h2>
                        <h3 className="mt-0.5 text-[10px] font-semibold text-swiggy-muted">
                          Order #{order.id}
                        </h3>
                      </div>
                      <span
                        className={`shrink-0 rounded-full px-2.5 py-1 text-[10px] font-bold ${
                          order.status === 'CANCELLED'
                            ? 'bg-swiggy-canvas text-swiggy-muted'
                            : 'bg-swiggy-green-soft text-swiggy-green-dark'
                        }`}
                      >
                        {order.status.replaceAll('_', ' ')}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-swiggy-muted">
                      <time dateTime={order.created_at}>
                        {new Date(order.created_at).toLocaleString()}
                      </time>
                      {' · '}
                      {itemCount} {itemCount === 1 ? 'item' : 'items'}
                    </p>
                  </div>
                  <ChevronRight
                    aria-hidden="true"
                    className="mt-2 size-5 shrink-0 text-swiggy-muted"
                  />
                </div>
                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-swiggy-border pt-3 text-sm">
                  <span className="text-xs font-medium text-swiggy-muted">
                    Payment: {order.payment_status.replaceAll('_', ' ')}
                  </span>
                  <span className="font-extrabold text-swiggy-ink">
                    {currency.format(Number(order.total_amount))}
                  </span>
                </div>
                {order.batch_id !== null ? (
                  <p className="mt-2 text-xs text-swiggy-muted">
                    Batch {order.batch_status?.replaceAll('_', ' ') ?? 'status unavailable'} ·
                    Delivery {order.delivery_status?.replaceAll('_', ' ') ?? 'not assigned'} ·{' '}
                    Pickup: {order.pickup_point_name}
                  </p>
                ) : null}
              </Link>
            )
          })}
        </div>
      )}
    </div>
  )
}

'use client'

import { useCallback, useEffect } from 'react'
import Link from 'next/link'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
import { orderQueryKeys, ordersApi } from '@/services/api/client'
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

  return (
    <div className="space-y-7">
      <section>
        <p className="text-sm font-semibold text-[#d66d35]">YOUR FOOD, YOUR ORDER</p>
        <h1 className="mt-1 text-3xl font-bold tracking-tight">My orders</h1>
        <p className="mt-2 text-sm text-muted">
          Each order and its item choices remain individually attributable to you.
        </p>
      </section>
      {orders.length === 0 ? (
        <EmptyState
          title="No orders yet"
          description="Join an open campus slot and choose items from its restaurant."
        />
      ) : (
        <div className="grid gap-4">
          {orders.map((order) => (
            <Link
              className="rounded-2xl border border-border bg-card p-5 transition hover:border-primary/40"
              href={`/student/orders/${order.id}`}
              key={order.id}
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="font-bold">Order #{order.id}</h2>
                  <p className="mt-1 text-sm text-muted">
                    {order.items.length} item{order.items.length === 1 ? '' : 's'} ·{' '}
                    {new Date(order.created_at).toLocaleString()}
                  </p>
                </div>
                <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-primary">
                  {order.status.replaceAll('_', ' ')}
                </span>
              </div>
              <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-sm">
                <span className="text-muted">
                  Payment: {order.payment_status.replaceAll('_', ' ')}
                </span>
                <span className="font-bold">
                  {currency.format(Number(order.total_amount))}
                </span>
              </div>
              {order.batch_id !== null ? (
                <p className="mt-2 text-xs text-muted">
                  Batch {order.batch_status?.replaceAll('_', ' ') ?? 'status unavailable'} ·
                  Delivery {order.delivery_status?.replaceAll('_', ' ') ?? 'not assigned'} ·{' '}
                  Pickup: {order.pickup_point_name}
                </p>
              ) : null}
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}

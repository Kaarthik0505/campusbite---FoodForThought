'use client'

import { useCallback, useEffect } from 'react'
import Link from 'next/link'
import { ArrowRight, ChevronRight, QrCode, UtensilsCrossed } from 'lucide-react'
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
          className="min-h-10 rounded-xl border border-[#E8DAD5] bg-white px-4 py-2 text-sm font-bold text-[#30231F]"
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
    <div className="space-y-5 pb-[calc(100px+env(safe-area-inset-bottom))]">
      <section>
        <p className="text-[11px] font-bold uppercase tracking-[0.12em] text-[#FE5300]">
          CampusBite
        </p>
        <h1 className="mt-1 text-2xl font-extrabold tracking-tight text-[#110500]">My orders</h1>
        <p className="mt-2 text-sm text-[#635B56]">
          Each order and its item choices remain individually attributable to you.
        </p>
      </section>
      {orders.length === 0 ? (
        <section className="rounded-2xl border border-[#F2D1C4] bg-gradient-to-br from-[#FFF7F2] to-white p-6 text-center shadow-[0_3px_12px_rgba(80,48,38,0.05)]">
          <div className="mx-auto grid size-14 place-items-center rounded-full bg-[#FFF1E9]">
            <UtensilsCrossed aria-hidden="true" className="size-6 text-[#FE5300]" />
          </div>
          <h2 className="mt-4 text-lg font-extrabold text-[#110500]">No orders yet</h2>
          <p className="mt-2 text-sm text-[#635B56]">
            Join or create a campus slot to order from a participating outlet.
          </p>
          <Link
            className="mt-5 inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-[#FE5300] px-5 py-3 text-sm font-extrabold text-white transition hover:bg-[#e94c00] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FE5300]"
            href="/student/slots"
          >
            Find a campus slot
            <ArrowRight aria-hidden="true" className="size-4" />
          </Link>
        </section>
      ) : (
        <div className="space-y-3">
          {orders.map((order) => {
            const itemCount = order.items.reduce((count, item) => count + item.quantity, 0)
            return (
              <Link
                className="block rounded-2xl border border-[#F2D1C4] bg-gradient-to-br from-[#FFF7F2] to-white p-4 shadow-[0_3px_12px_rgba(80,48,38,0.05)] transition hover:border-[#FE5300]/50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FE5300]"
                href={`/student/orders/${order.id}`}
                key={order.id}
              >
                <div className="flex items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <h2 className="truncate font-extrabold text-[#110500]">
                          {restaurantNames.get(order.restaurant_id) ??
                            `Restaurant #${order.restaurant_id}`}
                        </h2>
                        <h3 className="mt-0.5 text-[10px] font-semibold text-[#635B56]">
                          Order #{order.id}
                        </h3>
                      </div>
                      <span
                        className={`shrink-0 rounded-full px-2.5 py-1 text-[10px] font-bold ${
                          order.status === 'CANCELLED'
                            ? 'bg-[#F3F0ED] text-[#635B56]'
                            : 'bg-[#FFF1E9] text-[#FE5300]'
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
                    className="mt-2 size-5 shrink-0 text-[#81736D]"
                  />
                </div>
                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-[#F2D1C4] pt-3 text-sm">
                  <span className="text-xs font-medium text-[#635B56]">
                    Payment: {order.payment_status.replaceAll('_', ' ')}
                  </span>
                  <span className="font-extrabold text-[#110500]">
                    {currency.format(Number(order.total_amount))}
                  </span>
                </div>
                <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-[#635B56]">
                  <span>Slot #{order.slot_id}</span>
                  {order.batch_id !== null ? (
                    <span>Batch #{order.batch_id} · {order.batch_status?.replaceAll('_', ' ') ?? 'status unavailable'}</span>
                  ) : (
                    <span>Batch pending</span>
                  )}
                  {order.batch_id !== null ? (
                    <span>Pickup: {order.pickup_point_name}</span>
                  ) : null}
                </div>
                <div className="mt-2 inline-flex items-center gap-1.5 text-xs font-bold text-[#4F12A8]">
                  <QrCode aria-hidden="true" className="size-3.5" />
                  {order.status === 'COLLECTED'
                    ? 'Pickup completed'
                    : order.status === 'ARRIVED' && order.batch_status === 'ARRIVED'
                      ? 'Pickup QR available'
                      : order.batch_id !== null
                        ? 'Pickup QR pending arrival'
                        : 'Pickup QR pending batch'}
                </div>
              </Link>
            )
          })}
        </div>
      )}
    </div>
  )
}

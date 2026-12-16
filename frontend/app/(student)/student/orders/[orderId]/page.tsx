'use client'

import { useParams } from 'next/navigation'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useAuthStore } from '@/store/useAuthStore'
import { useRouter } from 'next/navigation'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { ApiError } from '@/services/api/client'
import {
  studentApi,
  studentQueryKeys,
} from '@/services/api/student'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'
import type { Role, OrderDetail } from '@/types/api'

export default function OrderDetailPage() {
  const params = useParams<{ orderId: string }>()
  const orderId = Number(params.orderId)
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const queryClient = useQueryClient()
  const router = useRouter()

  const orderQuery = useQuery({
    queryKey: studentQueryKeys.order(orderId),
    queryFn: () => studentApi.getOrder(accessToken as string, orderId),
    enabled: Boolean(accessToken),
  })

  const confirmMutation = useMutation({
    mutationFn: () =>
      studentApi.confirmPayment(accessToken as string, orderId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: studentQueryKeys.order(orderId) })
      void queryClient.invalidateQueries({ queryKey: studentQueryKeys.myOrders })
    },
  })

  const cancelMutation = useMutation({
    mutationFn: () => studentApi.cancelOrder(accessToken as string, orderId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: studentQueryKeys.order(orderId) })
      void queryClient.invalidateQueries({ queryKey: studentQueryKeys.myOrders })
      router.replace('/student/orders')
    },
  })

  const pickupQuery = useQuery({
    queryKey: studentQueryKeys.pickup(orderId),
    queryFn: () =>
      studentApi.getPickupCredential(accessToken as string, orderId),
    enabled:
      Boolean(accessToken) &&
      orderQuery.data?.status === 'ARRIVED',
  })

  const error = orderQuery.error
  const errorMessage =
    error instanceof ApiError && typeof error.detail === 'string'
      ? error.detail
      : error
        ? 'Unable to load order.'
        : null

  if (errorMessage) return <ErrorState message={errorMessage} />
  if (orderQuery.isLoading) return <LoadingState label="Loading order…" />
  if (!orderQuery.data) return null

  const order: OrderDetail = orderQuery.data
  const canConfirm =
    order.status === 'PENDING_PAYMENT' && order.payment_status === 'PENDING'
  const canCancel =
    order.status === 'PENDING_PAYMENT' || order.status === 'CONFIRMED'
  const canPickup = order.status === 'ARRIVED'

  return (
    <WorkspaceShell role={user?.role as Role}>
      <div className="space-y-6">
        <div>
          <p className="text-sm font-medium text-primary">Student workspace</p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight">
            Order {order.id}
          </h1>
          <p className="mt-2 text-sm leading-6 text-muted">
            Status: {order.status} &bull; Payment: {order.payment_status}
          </p>
          <p className="mt-1 text-sm font-medium">
            Subtotal: {order.items_subtotal} &bull; Delivery share:{' '}
            {order.delivery_share} &bull; Total: {order.total_amount}
          </p>
        </div>

        <section>
          <h2 className="text-lg font-semibold">Items</h2>
          {order.items.length === 0 ? (
            <EmptyState title="No items" description="This order has no items." />
          ) : (
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {order.items.map((item) => (
                <li key={item.id} className="rounded-xl border border-border bg-card p-4">
                  <h3 className="font-semibold">{item.name}</h3>
                  <p className="text-sm text-muted">
                    Quantity: {item.quantity} &bull; Unit: {item.unit_price}
                  </p>
                  <p className="mt-1 text-sm font-medium">
                    Line total: {item.line_total}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section>
          {canConfirm && !confirmMutation.isPending ? (
            <button
              className="inline-flex items-center gap-2 rounded-lg border border-border bg-primary text-primary-foreground px-4 py-2 text-sm hover:bg-primary/90"
              onClick={() => void confirmMutation.mutate()}
            >
              Confirm simulated payment
            </button>
          ) : confirmMutation.isPending ? (
            <span className="text-sm text-muted">Confirming payment…</span>
          ) : null}

          {canCancel && !cancelMutation.isPending ? (
            <button
              className="ml-3 inline-flex items-center gap-2 rounded-lg border border-border bg-destructive text-white px-4 py-2 text-sm hover:bg-red-700"
              onClick={() => void cancelMutation.mutate()}
            >
              Cancel order
            </button>
          ) : cancelMutation.isPending ? (
            <span className="ml-3 text-sm text-muted">Cancelling…</span>
          ) : null}

          {canPickup ? (
            <div className="mt-4 rounded-xl border border-border bg-card p-4">
              <h3 className="font-semibold">Pickup credential</h3>
              <p className="text-sm text-muted">
                Show this credential at the campus pickup point.
              </p>
              {pickupQuery.isLoading ? (
                <LoadingState label="Loading credential…" />
              ) : pickupQuery.data ? (
                <div className="mt-2 space-y-2">
                  <p className="text-sm font-mono">OTP: {pickupQuery.data.otp_code}</p>
                  <p className="text-sm font-mono">QR: {pickupQuery.data.qr_token}</p>
                </div>
              ) : pickupQuery.error ? (
                <ErrorState message="Unable to load pickup credential." />
              ) : null}
            </div>
          ) : order.status === 'COLLECTED' ? (
            <div className="mt-4 rounded-xl border border-border bg-green-50 p-4 text-green-800">
              <p className="text-sm">Order collected.</p>
            </div>
          ) : null}
        </section>
      </div>
    </WorkspaceShell>
  )
}

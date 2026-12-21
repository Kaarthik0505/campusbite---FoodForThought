'use client'

import Link from 'next/link'
import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'next/navigation'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
import { orderQueryKeys, ordersApi, slotQueryKeys, slotsApi } from '@/services/api/client'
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

export default function StudentOrderDetailPage() {
  const params = useParams<{ orderId: string }>()
  const orderId = Number(params.orderId)
  const validOrderId = Number.isSafeInteger(orderId) && orderId > 0
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const userId = user?.id ?? null
  const campusId = user?.campus_id ?? null
  const queryClient = useQueryClient()
  const [now, setNow] = useState(0)
  const [confirmCancellation, setConfirmCancellation] = useState(false)
  const [actionMessage, setActionMessage] = useState<string | null>(null)

  useEffect(() => {
    const interval = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(interval)
  }, [])

  const orderQuery = useQuery({
    queryKey: orderQueryKeys.detail(userId, orderId),
    queryFn: () => ordersApi.get(accessToken ?? '', orderId),
    enabled: Boolean(validOrderId && accessToken && user?.role === 'STUDENT'),
  })
  const orderData = orderQuery.data
  const pickupCredentialQuery = useQuery({
    queryKey: orderQueryKeys.pickupCredential(userId, orderId),
    queryFn: () => ordersApi.pickupCredential(accessToken ?? '', orderId),
    enabled: Boolean(
      orderData &&
        orderData.status === 'ARRIVED' &&
        orderData.batch_status === 'ARRIVED' &&
        accessToken &&
        user?.role === 'STUDENT',
    ),
    gcTime: 0,
    retry: false,
  })
  const slotQuery = useQuery({
    queryKey: slotQueryKeys.detail(userId, user?.campus_id ?? null, orderData?.slot_id ?? 0),
    queryFn: () => slotsApi.get(accessToken ?? '', orderData?.slot_id ?? 0),
    enabled: Boolean(orderData && accessToken && user?.role === 'STUDENT'),
    refetchInterval: 15_000,
  })
  const paymentsQuery = useQuery({
    queryKey: orderQueryKeys.payments(userId, orderId),
    queryFn: () => ordersApi.paymentHistory(accessToken ?? '', orderId),
    enabled: Boolean(orderData && accessToken && user?.role === 'STUDENT'),
  })
  useEffect(() => {
    if (!orderData) return
    if (orderData.status === 'ARRIVED' && orderData.batch_status === 'ARRIVED') return
    queryClient.removeQueries({
      queryKey: orderQueryKeys.pickupCredential(userId, orderId),
      exact: true,
    })
  }, [orderData, orderId, queryClient, userId])
  const invalidateOrderState = useCallback(
    async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: orderQueryKeys.all }),
        queryClient.invalidateQueries({ queryKey: slotQueryKeys.all }),
      ])
    },
    [queryClient],
  )
  const handleSocketEvent = useCallback(
    (event: CampusBiteEvent) => {
      if (!studentOrderTrackingEventTypes.has(event.event_type)) return
      void queryClient.invalidateQueries({ queryKey: orderQueryKeys.all })
      if (event.event_type.startsWith('slot.')) {
        void queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
      }
    },
    [queryClient],
  )
  const { status: socketStatus, subscribe } = useCampusBiteWebSocket(handleSocketEvent)

  useEffect(() => {
    if (socketStatus !== 'connected' || !validOrderId || user?.role !== 'STUDENT') {
      return
    }
    subscribe({ action: 'subscribe', scope: 'order', entity_id: orderId })
    if (campusId !== null) {
      subscribe({ action: 'subscribe', scope: 'campus', entity_id: campusId })
    }
    void invalidateOrderState()
  }, [campusId, invalidateOrderState, socketStatus, subscribe, orderId, user?.role, validOrderId])

  useEffect(() => {
    if (
      socketStatus === 'connected' &&
      user?.role === 'STUDENT' &&
      orderData?.batch_id != null
    ) {
      subscribe({ action: 'subscribe', scope: 'batch', entity_id: orderData.batch_id })
    }
  }, [orderData?.batch_id, socketStatus, subscribe, user?.role])

  const paymentMutation = useMutation({
    mutationFn: (idempotencyKey: string) =>
      ordersApi.payment(accessToken ?? '', orderId, idempotencyKey),
    onSuccess: async (result) => {
      queryClient.setQueryData(orderQueryKeys.detail(userId, orderId), result.order)
      setActionMessage(
        result.attempt.status === 'SUCCEEDED'
          ? 'Payment succeeded. The server confirmed your order.'
          : 'Payment simulation failed. Your order remains unpaid; you can retry while the slot is active.',
      )
      await invalidateOrderState()
    },
  })
  const cancellationMutation = useMutation({
    mutationFn: (idempotencyKey: string) =>
      ordersApi.cancel(accessToken ?? '', orderId, idempotencyKey),
    onSuccess: async (result) => {
      queryClient.setQueryData(orderQueryKeys.detail(userId, orderId), result.order)
      setConfirmCancellation(false)
      setActionMessage(
        result.refund_attempt?.status === 'FAILED'
          ? 'The simulated refund failed. Your order remains paid and has not been cancelled.'
          : result.refund_attempt
            ? 'The full simulated refund succeeded and your order is cancelled.'
            : 'Your unpaid order is cancelled.',
      )
      await invalidateOrderState()
    },
  })

  if (!validOrderId) return <ErrorState message="This order link is not valid." />
  if (orderQuery.isLoading) return <LoadingState label="Loading your order..." />
  if (orderQuery.isError || !orderQuery.data) {
    return (
      <div className="space-y-5">
        <Link className="text-sm font-semibold text-primary" href="/student/orders">
          Back to my orders
        </Link>
        <ErrorState message="We couldn't find this order in your account." />
      </div>
    )
  }

  const order = orderQuery.data
  const slotActive = Boolean(
    slotQuery.data?.status === 'OPEN' &&
      new Date(slotQuery.data.expires_at).getTime() > now,
  )
  const canPay =
    slotActive &&
    order.payment_status === 'PENDING' &&
    order.status === 'PENDING_PAYMENT'
  const canCancel =
    slotActive &&
    (order.payment_status === 'PENDING' || order.payment_status === 'PAID') &&
    order.status !== 'CANCELLED'
  const canRetry = paymentsQuery.data?.some(
    (attempt) => attempt.attempt_type === 'PAYMENT' && attempt.status === 'FAILED',
  )

  return (
    <div className="space-y-7">
      <Link className="text-sm font-semibold text-primary" href="/student/orders">
        Back to my orders
      </Link>
      <section>
        <p className="text-sm font-semibold text-[#d66d35]">INDIVIDUAL ORDER</p>
        <div className="mt-1 flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-3xl font-bold tracking-tight">Order #{order.id}</h1>
          <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-primary">
            {order.status.replaceAll('_', ' ')}
          </span>
        </div>
        <p className="mt-2 text-sm text-muted">
          Placed {new Date(order.created_at).toLocaleString()} · Slot #{order.slot_id}
        </p>
      </section>

      <section className="rounded-2xl border border-border bg-card p-5" aria-live="polite">
        <h2 className="text-lg font-bold">Order tracking</h2>
        <dl className="mt-3 space-y-2 text-sm">
          <div className="flex justify-between gap-4">
            <dt className="text-muted">Order status</dt>
            <dd className="font-semibold">{order.status.replaceAll('_', ' ')}</dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-muted">Slot status</dt>
            <dd className="font-semibold">
              {slotQuery.isError ? 'Unavailable' : slotQuery.data?.status ?? 'Checking status'}
            </dd>
          </div>
          {order.batch_id !== null ? (
            <>
              <div className="flex justify-between gap-4">
                <dt className="text-muted">Batch</dt>
                <dd className="font-semibold">#{order.batch_id}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-muted">Batch status</dt>
                <dd className="font-semibold">
                  {order.batch_status?.replaceAll('_', ' ') ?? 'Not available'}
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-muted">Delivery status</dt>
                <dd className="font-semibold">
                  {order.delivery_status?.replaceAll('_', ' ') ?? 'Not assigned'}
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-muted">Campus pickup point</dt>
                <dd className="font-semibold">{order.pickup_point_name}</dd>
              </div>
            </>
          ) : (
            <div>
              <dt className="sr-only">Batch assignment</dt>
              <dd className="text-muted">
                {order.payment_status === 'PAID'
                  ? 'Waiting for slot finalization and batch assignment.'
                  : 'A delivery batch has not been assigned.'}
              </dd>
            </div>
          )}
        </dl>
      </section>

      {order.status === 'ARRIVED' && order.batch_status === 'ARRIVED' ? (
        <section
          className="rounded-2xl border border-border bg-card p-5"
          aria-labelledby="pickup-credential-heading"
        >
          <h2 id="pickup-credential-heading" className="text-lg font-bold">
            Pickup credential
          </h2>
          <p className="mt-2 text-sm text-muted">
            Show either credential to operations staff at {order.pickup_point_name}. These
            credentials are private to this order.
          </p>
          {pickupCredentialQuery.isLoading ? (
            <p className="mt-4 text-sm text-muted">Loading your pickup credential…</p>
          ) : pickupCredentialQuery.isError ? (
            <p className="mt-4 text-sm text-red-700" role="alert">
              Your pickup credential could not be loaded. Refresh and try again.
            </p>
          ) : pickupCredentialQuery.data ? (
            <dl className="mt-4 grid gap-4 sm:grid-cols-2">
              <div>
                <dt className="text-sm font-semibold text-muted">OTP</dt>
                <dd className="mt-1 break-all rounded-lg bg-muted/30 p-3 font-mono text-lg font-bold">
                  {pickupCredentialQuery.data.otp_code}
                </dd>
              </div>
              <div>
                <dt className="text-sm font-semibold text-muted">QR token</dt>
                <dd className="mt-1 break-all rounded-lg bg-muted/30 p-3 font-mono text-sm">
                  {pickupCredentialQuery.data.qr_token}
                </dd>
              </div>
            </dl>
          ) : null}
        </section>
      ) : order.status === 'COLLECTED' ? (
        <section className="rounded-2xl border border-border bg-card p-5" role="status">
          <h2 className="text-lg font-bold">Pickup complete</h2>
          <p className="mt-2 text-sm text-muted">
            This order has been collected. Its pickup credential is no longer available.
          </p>
        </section>
      ) : order.batch_id !== null ? (
        <section className="rounded-2xl border border-border bg-card p-5">
          <h2 className="text-lg font-bold">Pickup credential</h2>
          <p className="mt-2 text-sm text-muted">
            Your credential will be available here once your order and delivery batch have arrived
            at the pickup point.
          </p>
        </section>
      ) : null}

      <section className="rounded-2xl border border-border bg-card p-5">
        <h2 className="text-lg font-bold">Items</h2>
        <ul className="mt-3 divide-y divide-border">
          {order.items.map((item) => (
            <li className="flex flex-wrap justify-between gap-3 py-4" key={item.id}>
              <div>
                <p className="font-semibold">{item.menu_item_name}</p>
                <p className="mt-1 text-sm text-muted">
                  {item.quantity} × {currency.format(Number(item.unit_price))}
                </p>
                {item.rejection_reason ? (
                  <p className="mt-1 text-xs text-red-700">
                    Rejected: {item.rejection_reason}
                  </p>
                ) : null}
              </div>
              <div className="text-right">
                <p className="font-semibold">{currency.format(Number(item.line_total))}</p>
                {item.rejected_at ? (
                  <p className="mt-1 text-xs font-semibold text-red-700">
                    Rejected · check refund history
                  </p>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className="rounded-2xl border border-border bg-card p-5">
        <h2 className="text-lg font-bold">Individual fee breakdown</h2>
        <dl className="mt-4 space-y-3 text-sm">
          <div className="flex justify-between gap-4">
            <dt className="text-muted">Items subtotal</dt>
            <dd>{currency.format(Number(order.items_subtotal))}</dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-muted">Delivery fee</dt>
            <dd>{currency.format(Number(order.delivery_fee))}</dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-muted">Platform fee</dt>
            <dd>{currency.format(Number(order.platform_fee))}</dd>
          </div>
          <div className="flex justify-between gap-4 border-t border-border pt-3 text-base font-bold">
            <dt>Total</dt>
            <dd>{currency.format(Number(order.total_amount))}</dd>
          </div>
        </dl>
        <p className="mt-4 text-xs text-muted">
          These values were calculated by CampusBite from the menu and server configuration.
        </p>
      </section>

      <section className="rounded-2xl border border-border bg-card p-5">
        <h2 className="text-lg font-bold">Individual payment</h2>
        <p className="mt-2 text-sm text-muted">
          Simulated payment only. Your payment amount is the persisted order total of{' '}
          {currency.format(Number(order.total_amount))}; CampusBite does not process a real payment.
        </p>
        {order.payment_status === 'PAID' ? (
          <p className="mt-3 font-semibold text-emerald-700" role="status">
            Payment confirmed by the server.
          </p>
        ) : null}
        {order.payment_status === 'REFUNDED' ? (
          <p className="mt-3 font-semibold text-muted" role="status">
            Full simulated refund recorded.
          </p>
        ) : null}
        {canPay ? (
          <button
            className="mt-4 rounded-lg bg-primary px-4 py-2.5 text-sm font-bold text-primary-foreground disabled:opacity-50"
            disabled={paymentMutation.isPending || cancellationMutation.isPending}
            onClick={() => {
              setActionMessage(null)
              paymentMutation.mutate(crypto.randomUUID())
            }}
            type="button"
          >
            {paymentMutation.isPending
              ? 'Processing simulated payment…'
              : canRetry
                ? 'Retry simulated payment'
                : 'Pay now (simulated)'}
          </button>
        ) : null}
        {!slotQuery.data && !slotQuery.isError ? (
          <p className="mt-3 text-sm text-muted">Checking whether the slot is still active…</p>
        ) : null}
        {slotQuery.isError ? (
          <p className="mt-3 text-sm text-red-700">
            Slot eligibility could not be verified. Payment and cancellation are disabled.
          </p>
        ) : null}
        {slotQuery.data &&
        !slotActive &&
        order.payment_status === 'PENDING' &&
        order.status === 'PENDING_PAYMENT' ? (
          <p className="mt-3 text-sm text-muted">
            Payment and retries are disabled because this slot is closed or unavailable.
          </p>
        ) : null}
        {actionMessage ? (
          <p className="mt-3 text-sm" role="status">
            {actionMessage}
          </p>
        ) : null}
        {paymentMutation.isError || cancellationMutation.isError ? (
          <p className="mt-3 text-sm text-red-700" role="alert">
            The request could not be completed. Refresh the order and payment history before retrying.
          </p>
        ) : null}
        {paymentsQuery.isLoading ? (
          <p className="mt-5 text-sm text-muted">Loading payment history…</p>
        ) : paymentsQuery.isError ? (
          <p className="mt-5 text-sm text-red-700">Payment history could not be loaded.</p>
        ) : (
          <div className="mt-5 border-t border-border pt-4">
            <h3 className="font-semibold">Payment attempt history</h3>
            {paymentsQuery.data?.length ? (
              <ul className="mt-2 space-y-2 text-sm">
                {paymentsQuery.data.map((attempt) => (
                  <li className="flex flex-wrap justify-between gap-2" key={attempt.id}>
                    <span>
                      {attempt.attempt_type} · {attempt.status} ·{' '}
                      {new Date(attempt.created_at).toLocaleString()}
                    </span>
                    <span>{currency.format(Number(attempt.amount))}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-sm text-muted">No payment attempts have been made.</p>
            )}
          </div>
        )}
      </section>

      {canCancel ? (
        <section className="rounded-2xl border border-border bg-card p-5">
          <h2 className="text-lg font-bold">Cancel this order</h2>
          <p className="mt-2 text-sm text-muted">
            {order.payment_status === 'PAID'
              ? 'Cancellation requires a full simulated refund of the original payment.'
              : 'This unpaid order will be cancelled and retained in your order history.'}
          </p>
          {confirmCancellation ? (
            <div className="mt-4 flex flex-wrap gap-3">
              <button
                className="rounded-lg bg-red-700 px-4 py-2.5 text-sm font-bold text-white disabled:opacity-50"
                disabled={cancellationMutation.isPending || paymentMutation.isPending}
                onClick={() => cancellationMutation.mutate(crypto.randomUUID())}
                type="button"
              >
                {cancellationMutation.isPending ? 'Cancelling…' : 'Confirm cancellation'}
              </button>
              <button
                className="rounded-lg border border-border px-4 py-2.5 text-sm font-semibold"
                onClick={() => setConfirmCancellation(false)}
                type="button"
              >
                Keep order
              </button>
            </div>
          ) : (
            <button
              className="mt-4 rounded-lg border border-red-300 px-4 py-2.5 text-sm font-bold text-red-700 disabled:opacity-50"
              disabled={paymentMutation.isPending || cancellationMutation.isPending}
              onClick={() => setConfirmCancellation(true)}
              type="button"
            >
              Cancel order
            </button>
          )}
        </section>
      ) : null}
      {slotQuery.data && !slotActive && order.status !== 'CANCELLED' ? (
        <p className="text-sm text-muted">
          Order cancellation and refund actions are disabled because the slot is closed or unavailable.
        </p>
      ) : null}
    </div>
  )
}

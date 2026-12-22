'use client'

import Link from 'next/link'
import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'next/navigation'
import { QRCodeSVG } from 'qrcode.react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronDown } from 'lucide-react'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
import { orderQueryKeys, ordersApi, slotQueryKeys, slotsApi } from '@/services/api/client'
import { useCampusBiteWebSocket } from '@/services/websocket/client'
import { useAuthStore } from '@/store/useAuthStore'
import {
  studentOrderTrackingEventTypes,
  type CampusBiteEvent,
} from '@/types/websocket'
import type { OrderRead, OrderStatus } from '@/types/api'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
})

const orderStatusLabels: Record<OrderStatus, string> = {
  PENDING_PAYMENT: 'Created · payment pending',
  CONFIRMED: 'Confirmed',
  CANCELLED: 'Cancelled',
  PREPARING: 'Preparing',
  READY: 'Ready for delivery',
  DISPATCHED: 'Dispatched',
  ARRIVED: 'Arrived at pickup point',
  COLLECTED: 'Completed',
}

function itemRefundStatusLabel(
  status: OrderRead['items'][number]['refund_status'],
): string {
  if (status === 'REFUNDED') return 'Refund succeeded'
  if (status === 'FAILED') return 'Refund failed · restaurant may retry'
  if (status === 'PENDING') return 'Refund pending'
  return 'Refund status not available'
}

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
  const paymentSummaryQuery = useQuery({
    queryKey: orderQueryKeys.paymentSummary(userId, orderId),
    queryFn: () => ordersApi.paymentSummary(accessToken ?? '', orderId),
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
        <Link className="text-sm font-semibold text-[#FE5300]" href="/student/orders">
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
  const isCancelled = order.status === 'CANCELLED'
  const showPayAction =
    order.payment_status === 'PENDING' && order.status === 'PENDING_PAYMENT'

  return (
    <div className="space-y-4 pb-[calc(210px+env(safe-area-inset-bottom))]">
      <Link className="text-sm font-semibold text-[#FE5300]" href="/student/orders">
        Back to my orders
      </Link>
      <section
        aria-live="polite"
        className={`rounded-2xl p-4 ${
          isCancelled
            ? 'bg-[#F3F0ED] text-[#635B56]'
            : 'bg-[#FFF1E9] text-[#FE5300]'
        }`}
      >
        <p className="text-xs font-bold uppercase tracking-wide">Order status</p>
        <div className="mt-1 flex flex-wrap items-center justify-between gap-2">
          <h1 className="text-lg font-extrabold">{orderStatusLabels[order.status]}</h1>
          <span className="rounded-full bg-white/70 px-2.5 py-1 text-[10px] font-bold">
            {order.status.replaceAll('_', ' ')}
          </span>
        </div>
        <p className="mt-2 text-xs">
          {slotQuery.data?.restaurant_name ?? `Restaurant #${order.restaurant_id}`} · Order #
          {order.id} · <time dateTime={order.created_at}>{new Date(order.created_at).toLocaleString()}</time>
        </p>
      </section>

      <section className="rounded-2xl border border-[#F2D1C4] bg-white p-4 shadow-[0_3px_12px_rgba(80,48,38,0.05)]" aria-live="polite">
        <h2 className="text-lg font-extrabold text-[#110500]">Order tracking</h2>
        <dl className="mt-3 space-y-2 text-sm">
          <div className="flex justify-between gap-4">
            <dt className="text-[#635B56]">Order status</dt>
            <dd className="font-semibold">{order.status.replaceAll('_', ' ')}</dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-[#635B56]">Slot status</dt>
            <dd className="font-semibold">
              {slotQuery.isError ? 'Unavailable' : slotQuery.data?.status ?? 'Checking status'}
            </dd>
          </div>
          {order.batch_id !== null ? (
            <>
              <div className="flex justify-between gap-4">
                <dt className="text-[#635B56]">Batch</dt>
                <dd className="font-semibold">#{order.batch_id}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-[#635B56]">Batch status</dt>
                <dd className="font-semibold">
                  {order.batch_status?.replaceAll('_', ' ') ?? 'Not available'}
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-[#635B56]">Delivery status</dt>
                <dd className="font-semibold">
                  {order.delivery_status?.replaceAll('_', ' ') ?? 'Not assigned'}
                </dd>
              </div>
              {order.fleet_status ? (
                <>
                  <div className="flex justify-between gap-4">
                    <dt className="text-[#635B56]">Fleet journey</dt>
                    <dd className="font-semibold">
                      {order.route_milestone?.replaceAll('_', ' ') ??
                        order.fleet_status.replaceAll('_', ' ')}
                    </dd>
                  </div>
                  {order.route_progress != null ? (
                    <div className="space-y-1">
                      <div
                        aria-label="Simulated fleet route progress"
                        aria-valuemax={100}
                        aria-valuemin={0}
                        aria-valuenow={order.route_progress}
                        className="h-2 overflow-hidden rounded-full bg-[#F3F0ED]"
                        role="progressbar"
                      >
                        <div
                          className="h-full bg-[#FE5300] transition-[width]"
                          style={{ width: `${order.route_progress}%` }}
                        />
                      </div>
                      <p className="text-right text-xs text-[#635B56]">
                        Simulated route · {order.route_progress}%
                        {order.route_is_schematic ? ' · schematic locations' : ''}
                      </p>
                    </div>
                  ) : null}
                </>
              ) : null}
              <div className="flex justify-between gap-4">
                <dt className="text-[#635B56]">Campus pickup point</dt>
                <dd className="font-semibold">{order.pickup_point_name}</dd>
              </div>
            </>
          ) : (
            <div>
              <dt className="sr-only">Batch assignment</dt>
              <dd className="text-[#635B56]">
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
          className="rounded-2xl border border-[#F2D1C4] bg-gradient-to-br from-[#FFF7F2] to-white p-5 shadow-[0_3px_12px_rgba(80,48,38,0.05)]"
          aria-labelledby="pickup-credential-heading"
        >
          <h2 id="pickup-credential-heading" className="text-lg font-extrabold text-[#110500]">
            Pickup credential
          </h2>
          <p className="mt-2 text-sm text-[#635B56]">
            Show either credential to operations staff at {order.pickup_point_name}. These
            credentials are private to this order.
          </p>
          {pickupCredentialQuery.isLoading ? (
            <p className="mt-4 text-sm text-[#635B56]">Loading your pickup credential…</p>
          ) : pickupCredentialQuery.isError ? (
            <p className="mt-4 text-sm text-red-700" role="alert">
              Your pickup credential could not be loaded. Refresh and try again.
            </p>
          ) : pickupCredentialQuery.data ? (
            <div className="mt-4 space-y-4">
              <div className="inline-flex flex-col items-center rounded-xl border border-[#F2D1C4] bg-white p-4">
                <QRCodeSVG
                  size={180}
                  value={JSON.stringify({
                    order_id: order.id,
                    qr_token: pickupCredentialQuery.data.qr_token,
                  })}
                />
                <span className="mt-2 text-xs font-medium text-[#635B56]">
                  Scan at pickup point (Order #{order.id})
                </span>
              </div>
              <dl className="grid gap-4 sm:grid-cols-2">
                <div>
                  <dt className="text-sm font-semibold text-[#635B56]">OTP</dt>
                  <dd className="mt-1 break-all rounded-lg bg-[#FFF7F2] p-3 font-mono text-lg font-bold">
                    {pickupCredentialQuery.data.otp_code}
                  </dd>
                </div>
                <div>
                  <dt className="text-sm font-semibold text-[#635B56]">QR token</dt>
                  <dd className="mt-1 break-all rounded-lg bg-[#FFF7F2] p-3 font-mono text-sm">
                    {pickupCredentialQuery.data.qr_token}
                  </dd>
                </div>
              </dl>
            </div>
          ) : null}
        </section>
      ) : order.status === 'COLLECTED' ? (
        <section className="rounded-2xl border border-[#F2D1C4] bg-white p-5" role="status">
          <h2 className="text-lg font-extrabold text-[#110500]">Pickup complete</h2>
          <p className="mt-2 text-sm text-[#635B56]">
            This order has been collected. Its pickup credential is no longer available.
          </p>
        </section>
      ) : order.batch_id !== null ? (
        <section className="rounded-2xl border border-[#F2D1C4] bg-white p-5">
          <h2 className="text-lg font-extrabold text-[#110500]">Pickup credential</h2>
          <p className="mt-2 text-sm text-[#635B56]">
            Your credential will be available here once your order and delivery batch have arrived
            at the pickup point.
          </p>
        </section>
      ) : null}

      <section className="rounded-2xl border border-[#F2D1C4] bg-white p-4 shadow-[0_3px_12px_rgba(80,48,38,0.05)]">
        <h2 className="text-lg font-extrabold text-[#110500]">Your items</h2>
        <ul className="mt-3 divide-y divide-[#F2D1C4]">
          {order.items.map((item) => (
            <li className="flex items-start justify-between gap-3 py-4" key={item.id}>
              <div className="min-w-0">
                <p className="font-bold text-[#110500]">{item.menu_item_name}</p>
                <div className="mt-1 flex items-center gap-2 text-sm text-[#635B56]">
                  <span className="rounded-md bg-[#F3F0ED] px-2 py-0.5 text-xs font-bold text-[#110500]">
                    × {item.quantity}
                  </span>
                  <span>{currency.format(Number(item.unit_price))} each</span>
                </div>
                {item.special_instructions ? (
                  <p className="mt-2 text-xs text-[#635B56]">
                    Note: {item.special_instructions}
                  </p>
                ) : null}
                {item.rejection_reason ? (
                  <p className="mt-1 text-xs text-red-700">
                    Rejected: {item.rejection_reason}
                  </p>
                ) : null}
              </div>
              <div className="text-right">
                <p className="font-bold text-[#110500]">
                  {currency.format(Number(item.line_total))}
                </p>
                {item.rejected_at ? (
                  <p
                    className={`mt-1 text-xs font-semibold ${
                      item.refund_status === 'REFUNDED'
                        ? 'text-[#15803D]'
                        : item.refund_status === 'FAILED'
                          ? 'text-red-700'
                          : 'text-[#635B56]'
                    }`}
                  >
                    {itemRefundStatusLabel(item.refund_status)}
                  </p>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      </section>

      <details className="group rounded-2xl border border-[#F2D1C4] bg-white p-4 shadow-[0_3px_12px_rgba(80,48,38,0.05)]">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-3 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FE5300]">
          <span className="text-base font-extrabold text-[#110500]">Bill Summary</span>
          <ChevronDown
            aria-hidden="true"
            className="size-5 text-[#635B56] transition group-open:rotate-180"
          />
        </summary>
        <dl className="mt-4 space-y-3 border-t border-[#F2D1C4] pt-4 text-sm">
          <div className="flex justify-between gap-4">
            <dt className="text-[#635B56]">Items subtotal</dt>
            <dd className="font-medium text-[#110500]">
              {currency.format(Number(order.items_subtotal))}
            </dd>
          </div>
          {Number(order.direct_item_tax_total) > 0 ? (
            <div className="flex justify-between gap-4">
              <dt className="text-[#635B56]">Item taxes</dt>
              <dd className="font-medium text-[#110500]">
                {currency.format(Number(order.direct_item_tax_total))}
              </dd>
            </div>
          ) : null}
          {Number(order.shared_item_charge_amount) > 0 ? (
            <div className="flex justify-between gap-4">
              <dt className="text-[#635B56]">Shared item charges</dt>
              <dd className="font-medium text-[#110500]">
                {currency.format(Number(order.shared_item_charge_amount))}
              </dd>
            </div>
          ) : null}
          <div className="flex justify-between gap-4">
            <dt className="text-[#635B56]">Base delivery fee</dt>
            <dd className="font-medium text-[#110500]">
              {currency.format(Number(order.delivery_fee))}
            </dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-[#635B56]">Platform fee</dt>
            <dd className="font-medium text-[#110500]">
              {currency.format(Number(order.platform_fee))}
            </dd>
          </div>
          <div className="flex justify-between gap-4 border-t border-[#F2D1C4] pt-3 text-base font-extrabold">
            <dt className="text-[#110500]">To Pay</dt>
            <dd className="text-[#110500]">
              {currency.format(Number(order.total_amount))}
            </dd>
          </div>
        </dl>
        <p className="mt-4 text-xs text-[#635B56]">
          These are the individual order charges confirmed by CampusBite.
        </p>
      </details>

      <section className="rounded-2xl border border-[#F2D1C4] bg-white p-4 shadow-[0_3px_12px_rgba(80,48,38,0.05)]">
        <h2 className="text-lg font-extrabold text-[#110500]">Payment</h2>
        <p className="mt-2 text-sm text-[#635B56]">
          Simulated payment only. Your payment amount is the persisted order total of{' '}
          {currency.format(Number(order.total_amount))}; CampusBite does not process a real payment.
        </p>
        <div aria-label="Payment method" className="mt-4 rounded-xl border border-[#F2D1C4] bg-[#FFF7F2] p-3" role="radiogroup">
          <div aria-checked="true" className="flex items-start gap-3" role="radio" tabIndex={0}>
            <span aria-hidden="true" className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full border-[6px] border-[#FE5300] bg-white" />
            <span className="min-w-0">
              <span className="block text-sm font-bold text-[#110500]">CampusBite simulated payment</span>
              <span className="mt-0.5 block text-xs text-[#635B56]">
                Uses the existing server payment flow; no real charge is made.
              </span>
            </span>
          </div>
        </div>
        {order.payment_status === 'PAID' ? (
          <p className="mt-3 font-semibold text-[#15803D]" role="status">
            Payment confirmed by the server.
          </p>
        ) : null}
        {order.payment_status === 'REFUNDED' ? (
          <p className="mt-3 font-semibold text-[#635B56]" role="status">
            Full simulated refund recorded.
          </p>
        ) : null}
        {paymentSummaryQuery.isLoading ? (
          <p className="mt-3 text-sm text-[#635B56]">Loading settled amounts…</p>
        ) : paymentSummaryQuery.isError ? (
          <p className="mt-3 text-sm text-red-700" role="alert">
            Settled payment totals could not be loaded.
          </p>
        ) : paymentSummaryQuery.data ? (
          <dl className="mt-4 space-y-2 border-t border-[#F2D1C4] pt-3 text-sm">
            <div className="flex justify-between gap-4">
              <dt className="text-[#635B56]">Original successful charge</dt>
              <dd className="font-semibold text-[#110500]">
                {paymentSummaryQuery.data.original_payment_amount === null
                  ? 'No successful payment'
                  : currency.format(Number(paymentSummaryQuery.data.original_payment_amount))}
              </dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-[#635B56]">Cumulative successful refunds</dt>
              <dd className="font-semibold text-[#110500]">
                {currency.format(Number(paymentSummaryQuery.data.successful_refund_total))}
              </dd>
            </div>
            <div className="flex justify-between gap-4 border-t border-[#F2D1C4] pt-2 font-extrabold">
              <dt className="text-[#110500]">Net amount paid</dt>
              <dd className="text-[#110500]">
                {currency.format(Number(paymentSummaryQuery.data.net_paid_amount))}
              </dd>
            </div>
          </dl>
        ) : null}
        {!slotQuery.data && !slotQuery.isError ? (
          <p className="mt-3 text-sm text-[#635B56]">Checking whether the slot is still active…</p>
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
          <p className="mt-3 text-sm text-[#635B56]">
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
      </section>

      <section className="rounded-2xl border border-[#F2D1C4] bg-white p-4 shadow-[0_3px_12px_rgba(80,48,38,0.05)]">
        <h2 className="text-lg font-extrabold text-[#110500]">Payment attempts</h2>
        {paymentsQuery.isLoading ? (
          <p className="mt-3 text-sm text-[#635B56]">Loading payment history…</p>
        ) : paymentsQuery.isError ? (
          <div className="mt-3">
            <p className="text-sm text-red-700" role="alert">Payment history could not be loaded.</p>
            <button
              className="mt-2 text-sm font-bold text-[#FE5300] underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FE5300]"
              onClick={() => void paymentsQuery.refetch()}
              type="button"
            >
              Try again
            </button>
          </div>
        ) : (
          <div className="mt-3">
            {paymentsQuery.data?.length ? (
              <ul className="divide-y divide-[#F2D1C4] text-sm">
                {paymentsQuery.data.map((attempt) => (
                  <li className="flex items-start justify-between gap-3 py-3" key={attempt.id}>
                    <div className="min-w-0">
                      <p className="font-semibold text-[#110500]">
                        {attempt.attempt_type} · {attempt.status}
                      </p>
                      <time
                        className="mt-1 block text-xs text-[#635B56]"
                        dateTime={attempt.created_at}
                      >
                        {new Date(attempt.created_at).toLocaleString()}
                      </time>
                    </div>
                    <span className="shrink-0 font-semibold text-[#110500]">
                      {currency.format(Number(attempt.amount))}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-[#635B56]">No payment attempts have been made.</p>
            )}
          </div>
        )}
      </section>

      {slotQuery.data && !slotActive && order.status !== 'CANCELLED' ? (
        <p className="text-sm text-[#635B56]">
          Order cancellation and refund actions are disabled because the slot is closed or unavailable.
        </p>
      ) : null}

      {showPayAction || canCancel ? (
        <aside
          aria-label="Order actions"
          className="fixed bottom-[calc(78px+env(safe-area-inset-bottom))] left-1/2 z-30 w-[calc(100%-32px)] max-w-[398px] -translate-x-1/2 rounded-2xl border border-[#F2D1C4] bg-white p-3 shadow-[0_8px_24px_rgba(80,48,38,0.12)]"
        >
          {confirmCancellation && canCancel ? (
            <div className="space-y-3">
              <p className="text-sm text-[#110500]">
                {order.payment_status === 'PAID'
                  ? 'Cancelling this paid order requests a full simulated refund.'
                  : 'This unpaid order will be cancelled and retained in your order history.'}
              </p>
              <div className="grid grid-cols-2 gap-2">
              <button
                className="min-h-11 rounded-xl bg-red-700 px-3 py-2 text-sm font-bold text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-700 disabled:cursor-not-allowed disabled:opacity-50"
                disabled={cancellationMutation.isPending || paymentMutation.isPending}
                onClick={() => cancellationMutation.mutate(crypto.randomUUID())}
                type="button"
              >
                {cancellationMutation.isPending ? 'Cancelling…' : 'Confirm'}
              </button>
              <button
                className="min-h-11 rounded-xl border border-[#F2D1C4] px-3 py-2 text-sm font-semibold text-[#110500] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FE5300]"
                onClick={() => setConfirmCancellation(false)}
                type="button"
              >
                Keep order
              </button>
              </div>
            </div>
          ) : (
            <div className="space-y-2">
              {showPayAction ? (
                <>
                  <button
                    className="min-h-12 w-full rounded-xl bg-[#FE5300] px-4 py-3 text-sm font-extrabold text-white transition hover:bg-[#e94c00] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FE5300] disabled:cursor-not-allowed disabled:opacity-55"
                    disabled={
                      !canPay || paymentMutation.isPending || cancellationMutation.isPending
                    }
                    onClick={() => {
                      setActionMessage(null)
                      paymentMutation.mutate(crypto.randomUUID())
                    }}
                    type="button"
                  >
                    {paymentMutation.isPending ? 'Processing payment…' : 'Pay Now'}
                  </button>
                  {!canPay ? (
                    <p className="px-1 text-center text-xs text-[#635B56]" id="order-action-reason">
                      {slotQuery.isError
                        ? 'Payment is disabled because slot eligibility could not be verified.'
                        : slotActive
                          ? 'Payment is temporarily unavailable.'
                          : 'Payment is disabled because this slot is closed or unavailable.'}
                    </p>
                  ) : null}
                </>
              ) : null}
              {canCancel ? (
                <button
                  className="min-h-11 w-full rounded-xl border border-[#F2D1C4] bg-white px-4 py-2.5 text-sm font-bold text-[#635B56] transition hover:bg-[#FFF7F2] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FE5300] disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={paymentMutation.isPending || cancellationMutation.isPending}
                  onClick={() => setConfirmCancellation(true)}
                  type="button"
                >
                  Cancel Order
                </button>
              ) : null}
            </div>
          )}
        </aside>
      ) : null}
    </div>
  )
}

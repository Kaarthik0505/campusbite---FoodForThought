'use client'

import Link from 'next/link'
import { useParams } from 'next/navigation'
import { useQuery } from '@tanstack/react-query'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
import { orderQueryKeys, ordersApi } from '@/services/api/client'
import { useAuthStore } from '@/store/useAuthStore'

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
  const orderQuery = useQuery({
    queryKey: orderQueryKeys.detail(userId, orderId),
    queryFn: () => ordersApi.get(accessToken ?? '', orderId),
    enabled: Boolean(validOrderId && accessToken && user?.role === 'STUDENT'),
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
              </div>
              <p className="font-semibold">{currency.format(Number(item.line_total))}</p>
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
    </div>
  )
}

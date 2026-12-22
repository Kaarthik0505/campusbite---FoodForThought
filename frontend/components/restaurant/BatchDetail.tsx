'use client'

import { BatchStatusBadge } from '@/components/restaurant/BatchStatusBadge'
import { RejectItemsControl } from '@/components/restaurant/RejectItemsControl'
import type { BatchDetail, BatchOrderItem } from '@/types/api'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
})

function formatOptionalCurrency(value: string | null | undefined): string {
  if (value == null) return 'Not available'
  return currency.format(Number(value))
}

function itemStatusLabel(item: BatchOrderItem): string | null {
  if (item.rejected_at == null) return null
  if (item.refund_status === 'REFUNDED') return 'Rejected · refunded'
  if (item.refund_status === 'FAILED') return 'Rejected · refund failed'
  if (item.refund_status === 'PENDING') return 'Rejected · refund pending'
  return 'Rejected'
}

function hasMissingPerOrderFeeSnapshots(batch: BatchDetail): boolean {
  return (
    batch.orders.length > 0 &&
    batch.orders.some(
      (order) =>
        order.direct_item_tax_total == null ||
        order.shared_item_charge_amount == null ||
        order.delivery_fee == null ||
        order.platform_fee == null,
    )
  )
}

export function BatchDetail({ batch }: { batch: BatchDetail }) {
  const showLegacyFeeWarning = hasMissingPerOrderFeeSnapshots(batch)

  return (
    <div className="space-y-6">
      <div className="rounded-[2rem] bg-[#173b32] p-6 text-white shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-xs font-semibold tracking-wide text-[#ffe2bd]">BATCH DETAILS</p>
            <h2 className="mt-1 text-2xl font-bold">Batch #{batch.id}</h2>
            <p className="mt-1 text-sm text-white/80">
              Slot #{batch.slot.id} · {new Date(batch.slot.starts_at).toLocaleString()} –{' '}
              {new Date(batch.slot.expires_at).toLocaleTimeString()}
              {batch.total_delivery_charge != null ? (
                <>
                  {' '}
                  · aggregated delivery charge{' '}
                  {currency.format(Number(batch.total_delivery_charge))}
                </>
              ) : null}
            </p>
            {showLegacyFeeWarning ? (
              <p className="mt-1 text-xs text-muted">
                Legacy order snapshots are missing per-order fee or charge details. Individual
                delivery fees cannot be verified from the batch total.
              </p>
            ) : null}
            {batch.preparation_items.length === 0 ? (
              <p
                className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm font-medium text-amber-900"
                role="status"
              >
                No fulfillable paid items remain. This batch cannot be acknowledged or advanced.
              </p>
            ) : null}
            {batch.vehicle_name ? (
              <div className="mt-3 space-y-2 rounded-lg border border-border bg-muted/20 px-3 py-2 text-sm">
                <p>
                  {batch.vehicle_name} assigned · {batch.vehicle_type?.replaceAll('_', ' ')} ·{' '}
                  {batch.route_milestone?.replaceAll('_', ' ') ??
                    batch.tracking_status?.replaceAll('_', ' ')}
                </p>
                <p className="text-xs text-muted">
                  Capacity {batch.vehicle_capacity ?? 'not available'} load units ·{' '}
                  {batch.used_capacity ?? 0} used · {batch.remaining_capacity ?? 0} remaining ·{' '}
                  {batch.item_count ?? 0} items across {batch.order_count ?? 0} orders
                </p>
                {batch.route_progress != null ? (
                  <>
                    <div
                      aria-label="Simulated fleet route progress"
                      aria-valuemax={100}
                      aria-valuemin={0}
                      aria-valuenow={batch.route_progress}
                      className="h-2 overflow-hidden rounded-full bg-muted/40"
                      role="progressbar"
                    >
                      <div
                        className="h-full bg-primary transition-[width]"
                        style={{ width: `${batch.route_progress}%` }}
                      />
                    </div>
                    <p className="text-xs text-muted">
                      Simulated journey · {batch.route_progress}%
                      {batch.route_is_schematic ? ' · schematic locations' : ''}
                    </p>
                  </>
                ) : null}
              </div>
            ) : null}
          </div>
          <BatchStatusBadge status={batch.status} />
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <section className="rounded-2xl border border-border bg-card p-6 lg:col-span-3">
          <h3 className="text-sm font-semibold">Orders ({batch.orders.length})</h3>
          {batch.orders.length === 0 ? (
            <p className="mt-3 text-sm text-muted">No active orders in this batch.</p>
          ) : (
            <ul className="mt-3 divide-y divide-border">
              {batch.orders.map((order) => (
                <li className="py-3" key={order.id}>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                    <span className="font-medium">Order #{order.id}</span>
                    <div className="text-right text-muted">
                      <p>
                        {order.status} · {order.payment_status} ·{' '}
                        {currency.format(Number(order.total_amount))}
                      </p>
                      <p className="mt-1 text-xs">
                        Items {currency.format(Number(order.items_subtotal))} · Item tax{' '}
                        {formatOptionalCurrency(order.direct_item_tax_total)} · Shared charge{' '}
                        {formatOptionalCurrency(order.shared_item_charge_amount)} · Delivery fee{' '}
                        {formatOptionalCurrency(order.delivery_fee)} · Platform fee{' '}
                        {formatOptionalCurrency(order.platform_fee)}
                      </p>
                    </div>
                  </div>
                  <ul className="mt-2 space-y-1 text-sm text-muted">
                    {order.items.map((item) => {
                      const statusLabel = itemStatusLabel(item)
                      const rejected = statusLabel != null
                      return (
                        <li
                          className={`flex flex-wrap items-start justify-between gap-2 ${
                            rejected ? 'opacity-70' : ''
                          }`}
                          key={item.id}
                        >
                          <span>
                            {item.quantity} × {item.name} ·{' '}
                            {currency.format(Number(item.unit_price))} each
                            {item.special_instructions ? (
                              <span className="block text-xs italic text-muted/90">
                                Note: {item.special_instructions}
                              </span>
                            ) : null}
                            {rejected && item.rejection_reason ? (
                              <span className="block text-xs text-red-800">
                                Reason: {item.rejection_reason}
                              </span>
                            ) : null}
                          </span>
                          {statusLabel ? (
                            <span className="rounded-full bg-red-50 px-2 py-0.5 text-[11px] font-semibold text-red-800">
                              {statusLabel}
                            </span>
                          ) : null}
                        </li>
                      )
                    })}
                  </ul>
                  <RejectItemsControl batch={batch} order={order} />
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-2xl border border-border bg-card p-6 lg:col-span-2">
          <h3 className="text-sm font-semibold">Preparation quantities</h3>
          {batch.preparation_items.length === 0 ? (
            <p className="mt-3 text-sm text-muted">Nothing to prepare yet.</p>
          ) : (
            <table className="mt-3 w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wide text-muted">
                  <th className="pb-2">Item</th>
                  <th className="pb-2 text-right">Qty</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {batch.preparation_items.map((item) => (
                  <tr key={item.menu_item_id}>
                    <td className="py-2">{item.name}</td>
                    <td className="py-2 text-right font-semibold">{item.quantity}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>
    </div>
  )
}

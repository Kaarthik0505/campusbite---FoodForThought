import { BatchStatusBadge } from '@/components/restaurant/BatchStatusBadge'
import type { BatchDetail } from '@/types/api'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
})

export function BatchDetail({ batch }: { batch: BatchDetail }) {
  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-border bg-card p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">Batch #{batch.id}</h2>
            <p className="mt-1 text-sm text-muted">
              Slot #{batch.slot.id} · {new Date(batch.slot.starts_at).toLocaleString()} –{' '}
              {new Date(batch.slot.expires_at).toLocaleTimeString()} · overall delivery{' '}
              {currency.format(Number(batch.total_delivery_charge))}
            </p>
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
                    <span className="text-muted">
                      {order.status} · {order.payment_status} ·{' '}
                      {currency.format(Number(order.total_amount))}
                    </span>
                  </div>
                  <ul className="mt-2 space-y-1 text-sm text-muted">
                    {order.items.map((item) => (
                      <li key={`${order.id}-${item.menu_item_id}`}>
                        {item.quantity} × {item.name} ·{' '}
                        {currency.format(Number(item.unit_price))} each
                      </li>
                    ))}
                  </ul>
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

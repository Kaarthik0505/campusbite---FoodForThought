import Link from 'next/link'
import { BatchStatusBadge } from '@/components/restaurant/BatchStatusBadge'
import type { BatchQueueItem } from '@/types/api'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
})

export function BatchCard({ batch }: { batch: BatchQueueItem }) {
  return (
    <Link
      href={`/restaurant/batches/${batch.id}`}
      className="block rounded-2xl border border-border bg-card p-4 transition hover:border-primary hover:shadow-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm font-semibold">Batch #{batch.id}</p>
          <p className="mt-0.5 text-xs text-muted">
            Slot #{batch.slot_id} ·{' '}
            {batch.finalized_at
              ? new Date(batch.finalized_at).toLocaleString()
              : 'Not finalized'}
          </p>
        </div>
        <BatchStatusBadge status={batch.status} />
      </div>
      <dl className="mt-3 flex flex-wrap gap-2 text-xs text-muted">
        <div className="rounded-full bg-[#faf7f2] px-3 py-1">
          <dt className="inline font-semibold text-[#173b32]">{batch.order_count}</dt>{' '}
          <dd className="inline">orders</dd>
        </div>
        <div className="rounded-full bg-[#faf7f2] px-3 py-1">
          <dt className="inline font-semibold text-[#173b32]">{batch.item_count}</dt>{' '}
          <dd className="inline">items</dd>
        </div>
        {batch.total_delivery_charge != null ? (
          <div className="rounded-full bg-[#faf7f2] px-3 py-1">
            <dt className="inline font-semibold text-[#173b32]">
              {currency.format(Number(batch.total_delivery_charge))}
            </dt>{' '}
            <dd className="inline">delivery charge</dd>
          </div>
        ) : null}
      </dl>
      {batch.item_count === 0 ? (
        <p
          className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-900"
          role="status"
        >
          No fulfillable paid items remain. This batch cannot be actioned.
        </p>
      ) : null}
    </Link>
  )
}

import type { RestaurantOverview } from '@/types/api'
import { BatchStatusBadge } from '@/components/restaurant/BatchStatusBadge'
import type { BatchStatus } from '@/types/api'

const TRACKED_STATUSES: BatchStatus[] = [
  'CREATED',
  'SUBMITTED',
  'ACCEPTED',
  'PREPARING',
  'READY',
  'CANCELLED',
]

export function RestaurantSummary({ overview }: { overview: RestaurantOverview }) {
  const { restaurant, status_counts: statusCounts, pending_decisions: pending } = overview

  return (
    <section className="rounded-2xl border border-border bg-card p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">{restaurant.name}</h2>
          <p className="mt-1 text-sm text-muted">
            {restaurant.cuisine_type} · Campus #{restaurant.campus_id}
          </p>
        </div>
        <div className="text-right">
          <p className="text-3xl font-bold tracking-tight">{pending}</p>
          <p className="text-xs font-medium uppercase tracking-wide text-muted">
            Pending decisions
          </p>
        </div>
      </div>
      <dl className="mt-5 flex flex-wrap gap-3">
        {TRACKED_STATUSES.map((status) => (
          <div
            key={status}
            className="flex items-center gap-2 rounded-xl border border-border px-3 py-2"
          >
            <BatchStatusBadge status={status} />
            <span className="text-sm font-semibold">{statusCounts[status] ?? 0}</span>
          </div>
        ))}
      </dl>
    </section>
  )
}

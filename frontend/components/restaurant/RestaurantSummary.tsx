import { Clock3, Store } from 'lucide-react'
import type { RestaurantOverview, BatchStatus } from '@/types/api'
import { BatchStatusBadge } from '@/components/restaurant/BatchStatusBadge'

const TRACKED_STATUSES: BatchStatus[] = [
  'SUBMITTED',
  'ACCEPTED',
  'PREPARING',
  'READY',
  'CANCELLED',
]

export function RestaurantSummary({ overview }: { overview: RestaurantOverview }) {
  const { restaurant, status_counts: statusCounts, pending_decisions: pending } = overview

  return (
    <section className="rounded-[1.75rem] border border-border bg-card p-6 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-border/70 pb-5">
        <div className="flex items-center gap-3.5">
          <div className="flex size-12 items-center justify-center rounded-2xl bg-[#173b32] text-[#ffe2bd]">
            <Store aria-hidden="true" className="size-6" />
          </div>
          <div>
            <h2 className="text-xl font-bold tracking-tight text-foreground">{restaurant.name}</h2>
            <p className="mt-0.5 text-sm text-muted">
              {restaurant.cuisine_type} · Campus #{restaurant.campus_id}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3 rounded-2xl bg-[#faf7f2] px-4 py-3 border border-border/60">
          <Clock3 aria-hidden="true" className="size-5 text-[#173b32]" />
          <div>
            <p className="text-2xl font-bold leading-none text-[#173b32]">{pending}</p>
            <p className="mt-1 text-[11px] font-semibold uppercase tracking-wider text-muted">
              Awaiting acknowledgement
            </p>
          </div>
        </div>
      </div>
      <dl className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {TRACKED_STATUSES.map((status) => (
          <div
            key={status}
            className="flex items-center justify-between rounded-2xl border border-border/70 bg-[#faf7f2]/70 px-3.5 py-3"
          >
            <BatchStatusBadge status={status} />
            <span className="text-lg font-bold text-[#173b32]">{statusCounts[status] ?? 0}</span>
          </div>
        ))}
      </dl>
    </section>
  )
}

'use client'

import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import {
  ArrowRight,
  Building2,
  ClipboardList,
  Package,
  Truck,
  type LucideIcon,
} from 'lucide-react'
import { useAuthStore } from '@/store/useAuthStore'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { ApiError } from '@/services/api/client'
import { operationsApi, operationsQueryKeys } from '@/services/api/operations'
import { FleetConfigurationPanel } from '@/components/operations/FleetConfigurationPanel'
import type { OperationsOverview } from '@/types/api'

const overviewCards: {
  label: string
  key: 'campus_count' | 'batch_count' | 'assignment_count' | 'order_count'
  icon: LucideIcon
  iconStyle: string
}[] = [
  {
    label: 'Campuses',
    key: 'campus_count',
    icon: Building2,
    iconStyle: 'bg-swiggy-orange-soft text-swiggy-orange',
  },
  {
    label: 'Batches',
    key: 'batch_count',
    icon: Package,
    iconStyle: 'bg-swiggy-green-soft text-swiggy-green-dark',
  },
  {
    label: 'Assignments',
    key: 'assignment_count',
    icon: Truck,
    iconStyle: 'bg-swiggy-store-bg text-swiggy-green-dark',
  },
  {
    label: 'Orders',
    key: 'order_count',
    icon: ClipboardList,
    iconStyle: 'bg-swiggy-canvas text-swiggy-muted',
  },
]

function StatusPanel({
  title,
  emptyMessage,
  counts,
}: {
  title: string
  emptyMessage: string
  counts: Record<string, number>
}) {
  const statuses = Object.entries(counts)

  return (
    <section className="rounded-2xl border border-swiggy-border bg-white p-5 sm:p-6">
      <h2 className="text-lg font-bold tracking-tight text-swiggy-ink">{title}</h2>
      {statuses.length === 0 ? (
        <p className="mt-4 rounded-xl bg-swiggy-canvas px-4 py-5 text-sm text-swiggy-muted">
          {emptyMessage}
        </p>
      ) : (
        <ul className="mt-4 space-y-2">
          {statuses.map(([status, count]) => (
            <li
              className="flex items-center justify-between rounded-xl bg-swiggy-canvas px-4 py-3"
              key={status}
            >
              <span className="text-sm font-semibold text-swiggy-ink">
                {status.replaceAll('_', ' ')}
              </span>
              <span className="rounded-full bg-white px-3 py-1 text-sm font-bold text-swiggy-ink">
                {count}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export default function OperationsDashboardPage() {
  const accessToken = useAuthStore((state) => state.accessToken)

  const query = useQuery({
    queryKey: operationsQueryKeys.overview,
    queryFn: () => operationsApi.overview(accessToken as string),
    enabled: Boolean(accessToken),
  })
  const errorMessage =
    query.error instanceof ApiError && typeof query.error.detail === 'string'
      ? query.error.detail
      : query.error
        ? 'Unable to load operations overview.'
        : null

  if (errorMessage) return <ErrorState message={errorMessage} />
  if (query.isLoading || !query.data)
    return <LoadingState label="Loading operations overview…" />

  const overview: OperationsOverview = query.data

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.12em] text-swiggy-orange">
            Operations workspace
          </p>
          <h1 className="mt-1 text-2xl font-extrabold tracking-tight text-swiggy-ink">
            Operations dashboard
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-swiggy-muted">
            Monitor batches, delivery assignments, and pickups across all campuses.
          </p>
        </div>
        <Link
          className="inline-flex items-center gap-2 rounded-full bg-swiggy-orange px-5 py-3 text-sm font-bold text-white transition-colors hover:bg-[#e94b00]"
          href="/operations/batches"
        >
          View batch queue
          <ArrowRight aria-hidden="true" className="size-4" />
        </Link>
      </header>

      <section aria-labelledby="operations-overview-heading" className="space-y-3">
        <h2
          className="text-lg font-bold tracking-tight text-swiggy-ink"
          id="operations-overview-heading"
        >
          At a glance
        </h2>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {overviewCards.map(({ label, key, icon: Icon, iconStyle }) => (
            <article
              className="rounded-2xl border border-swiggy-border bg-white p-4 sm:p-5"
              key={key}
            >
              <div className="flex items-center justify-between gap-3">
                <p className="text-sm font-semibold text-swiggy-muted">{label}</p>
                <span className={`grid size-10 place-items-center rounded-xl ${iconStyle}`}>
                  <Icon aria-hidden="true" className="size-5" />
                </span>
              </div>
              <p className="mt-4 text-3xl font-extrabold tracking-tight text-swiggy-ink">
                {overview[key]}
              </p>
            </article>
          ))}
        </div>
      </section>

      <section aria-label="Operational statuses" className="grid gap-4 lg:grid-cols-2">
        <StatusPanel
          counts={overview.batch_status_counts}
          emptyMessage="No batches have been created yet."
          title="Batch status"
        />
        <StatusPanel
          counts={overview.assignment_status_counts}
          emptyMessage="No delivery assignments have been made yet."
          title="Assignment status"
        />
      </section>

      <section aria-label="Fleet capacity" className="rounded-2xl border border-swiggy-border bg-white p-5 sm:p-6">
        <h2 className="text-lg font-bold tracking-tight text-swiggy-ink">Fleet capacity</h2>
        <div className="mt-4">
          <FleetConfigurationPanel />
        </div>
      </section>
    </div>
  )
}

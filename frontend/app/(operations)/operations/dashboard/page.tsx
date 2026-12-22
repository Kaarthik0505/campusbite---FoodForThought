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
  const fleetVehiclesQuery = useQuery({
    queryKey: ['operations', 'fleet', 'vehicles'],
    queryFn: () => operationsApi.fleetVehicles(accessToken as string),
    enabled: Boolean(accessToken),
  })
  const fleetPartnersQuery = useQuery({
    queryKey: ['operations', 'fleet', 'partners'],
    queryFn: () => operationsApi.fleetPartners(accessToken as string),
    enabled: Boolean(accessToken),
  })
  const fleetClassesQuery = useQuery({
    queryKey: ['operations', 'fleet', 'classes'],
    queryFn: () => operationsApi.fleetClasses(accessToken as string),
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
        {fleetVehiclesQuery.isLoading ? (
          <p className="mt-4 text-sm text-swiggy-muted">Loading fleet capacity…</p>
        ) : fleetVehiclesQuery.isError ? (
          <p className="mt-4 text-sm text-red-700">Fleet capacity could not be loaded.</p>
        ) : (
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {(fleetVehiclesQuery.data ?? []).map((vehicle) => (
              <article
                className="rounded-xl border border-swiggy-border bg-swiggy-canvas p-4"
                key={vehicle.id}
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="font-bold text-swiggy-ink">{vehicle.name}</p>
                    <p className="mt-1 text-xs text-swiggy-muted">{vehicle.vehicle_type}</p>
                  </div>
                  <span
                    className={`rounded-full px-2 py-1 text-[10px] font-bold ${
                      vehicle.is_available
                        ? 'bg-swiggy-green-soft text-swiggy-green-dark'
                        : 'bg-red-50 text-red-700'
                    }`}
                  >
                    {vehicle.is_available ? 'Available' : 'Assigned'}
                  </span>
                </div>
                <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
                  <div>
                    <dt className="text-swiggy-muted">Min items</dt>
                    <dd className="font-bold">{vehicle.min_item_capacity}</dd>
                  </div>
                  <div>
                    <dt className="text-swiggy-muted">Max items</dt>
                    <dd className="font-bold">{vehicle.max_item_capacity}</dd>
                  </div>
                  <div>
                    <dt className="text-swiggy-muted">Operational</dt>
                    <dd className="font-bold">{vehicle.is_operational ? 'Yes' : 'No'}</dd>
                  </div>
                  <div>
                    <dt className="text-swiggy-muted">Active</dt>
                    <dd className="font-bold">{vehicle.is_active ? 'Yes' : 'No'}</dd>
                  </div>
                </dl>
              </article>
            ))}
          </div>
        )}
        {fleetClassesQuery.data?.length ? (
          <div className="mt-5">
            <h3 className="text-sm font-bold text-swiggy-ink">Configured vehicle classes</h3>
            <div className="mt-2 grid gap-2 sm:grid-cols-3">
              {fleetClassesQuery.data.map((config) => (
                <div
                  className="rounded-xl border border-swiggy-border bg-white p-3 text-xs"
                  key={config.vehicle_type}
                >
                  <p className="font-bold">{config.vehicle_type.replaceAll('_', ' ')}</p>
                  <p className="mt-1 text-swiggy-muted">
                    {config.maximum_fleet_count} maximum ·{' '}
                    {config.minimum_vehicle_capacity}-{config.maximum_vehicle_capacity} load units
                  </p>
                </div>
              ))}
            </div>
          </div>
        ) : null}

        <div className="mt-5 flex flex-wrap gap-3 text-sm">
          <span className="rounded-full bg-swiggy-canvas px-3 py-1">
            Available partners:{' '}
            <strong>
              {(fleetPartnersQuery.data ?? []).filter((partner) => partner.is_available).length}
            </strong>
          </span>
          <span className="rounded-full bg-swiggy-canvas px-3 py-1">
            Available vehicles:{' '}
            <strong>
              {(fleetVehiclesQuery.data ?? []).filter((vehicle) => vehicle.is_available).length}
            </strong>
          </span>
        </div>
      </section>
    </div>
  )
}

'use client'

import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { ArrowRight } from 'lucide-react'
import { BatchQueue } from '@/components/restaurant/BatchQueue'
import { RestaurantSummary } from '@/components/restaurant/RestaurantSummary'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { useRestaurantEvents } from '@/hooks/useRestaurantEvents'
import { restaurantApi, restaurantQueryKeys } from '@/services/api/restaurant'
import { ApiError } from '@/services/api/client'
import { useAuthStore } from '@/store/useAuthStore'

export default function RestaurantDashboardPage() {
  const accessToken = useAuthStore((state) => state.accessToken)
  const wsStatus = useRestaurantEvents()

  const overviewQuery = useQuery({
    queryKey: restaurantQueryKeys.overview,
    queryFn: () => restaurantApi.overview(accessToken as string),
    enabled: Boolean(accessToken),
  })
  const queueQuery = useQuery({
    queryKey: restaurantQueryKeys.batches('ALL', 1),
    queryFn: () => restaurantApi.listBatches(accessToken as string, { page: 1, pageSize: 5 }),
    enabled: Boolean(accessToken),
  })

  const error = overviewQuery.error ?? queueQuery.error
  const errorMessage =
    error instanceof ApiError && typeof error.detail === 'string'
      ? error.detail
      : error
        ? 'Unable to load the restaurant workspace.'
        : null

  return (
    <div className="space-y-6">
      <section className="rounded-[2rem] bg-[#173b32] px-6 py-8 text-white shadow-sm">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-xs font-semibold tracking-wide text-[#ffe2bd]">
              RESTAURANT WORKSPACE
            </p>
            <h1 className="mt-2 text-3xl font-bold tracking-tight">Dashboard</h1>
            <p className="mt-3 max-w-2xl text-sm leading-6 text-white/80">
              Review incoming batches, accept or reject them, and track kitchen preparation.
              Live updates {wsStatus === 'connected' ? 'connected' : 'reconnecting'}.
            </p>
          </div>
          <Link
            className="inline-flex items-center gap-2 rounded-full bg-[#ffe2bd] px-5 py-2.5 text-sm font-semibold text-[#173b32] transition hover:bg-[#ffe2bd]/90"
            href="/restaurant/batches"
          >
            View batch queue
            <ArrowRight aria-hidden="true" className="size-4" />
          </Link>
        </div>
      </section>

      {errorMessage ? <ErrorState message={errorMessage} /> : null}
      {overviewQuery.isLoading ? <LoadingState label="Loading restaurant overview…" /> : null}
      {overviewQuery.data ? <RestaurantSummary overview={overviewQuery.data} /> : null}

      <section>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-lg font-semibold">Latest batches</h2>
          <Link className="text-sm font-medium text-primary hover:underline" href="/restaurant/batches">
            See all
          </Link>
        </div>
        {queueQuery.isLoading ? (
          <LoadingState label="Loading batches…" />
        ) : queueQuery.data ? (
          <BatchQueue batches={queueQuery.data.items} />
        ) : null}
      </section>
    </div>
  )
}

'use client'

import { useState } from 'react'
import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, ChevronLeft, ChevronRight } from 'lucide-react'
import { BatchQueue } from '@/components/restaurant/BatchQueue'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { useRestaurantEvents } from '@/hooks/useRestaurantEvents'
import { restaurantApi, restaurantQueryKeys } from '@/services/api/restaurant'
import { ApiError } from '@/services/api/client'
import { useAuthStore } from '@/store/useAuthStore'
import type { BatchStatus } from '@/types/api'

const STATUS_OPTIONS: Array<BatchStatus | 'ALL'> = [
  'ALL',
  'SUBMITTED',
  'ACCEPTED',
  'PREPARING',
  'READY',
  'ASSIGNED',
  'DISPATCHED',
  'ARRIVED',
  'COMPLETED',
  'CANCELLED',
]

const PAGE_SIZE = 10

export default function RestaurantBatchQueuePage() {
  const accessToken = useAuthStore((state) => state.accessToken)
  useRestaurantEvents()
  const [status, setStatus] = useState<BatchStatus | 'ALL'>('ALL')
  const [page, setPage] = useState(1)

  const batchesQuery = useQuery({
    queryKey: restaurantQueryKeys.batches(status, page),
    queryFn: () =>
      restaurantApi.listBatches(accessToken as string, {
        status: status === 'ALL' ? undefined : status,
        page,
        pageSize: PAGE_SIZE,
      }),
    enabled: Boolean(accessToken),
  })

  const totalPages = batchesQuery.data
    ? Math.max(1, Math.ceil(batchesQuery.data.total / PAGE_SIZE))
    : 1

  const errorMessage =
    batchesQuery.error instanceof ApiError && typeof batchesQuery.error.detail === 'string'
      ? batchesQuery.error.detail
      : batchesQuery.error
        ? 'Unable to load the batch queue.'
        : null

  return (
    <div className="space-y-6">
      <section className="rounded-[2rem] bg-[#173b32] px-6 py-8 text-white shadow-sm">
        <Link
          className="inline-flex items-center gap-2 text-xs font-semibold tracking-wide text-[#ffe2bd] hover:underline"
          href="/restaurant/dashboard"
        >
          <ArrowLeft aria-hidden="true" className="size-4" />
          BACK TO DASHBOARD
        </Link>
        <h1 className="mt-3 text-3xl font-bold tracking-tight">Batch queue</h1>
        <p className="mt-2 max-w-2xl text-sm text-white/80">
          Every submitted batch assigned to your restaurant. Acknowledge batches, then track
          preparation.
        </p>
      </section>

      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm font-medium" htmlFor="status-filter">
          Status
        </label>
        <select
          className="rounded-lg border border-border bg-card px-3 py-2 text-sm"
          id="status-filter"
          onChange={(event) => {
            setStatus(event.target.value as BatchStatus | 'ALL')
            setPage(1)
          }}
          value={status}
        >
          {STATUS_OPTIONS.map((option) => (
            <option key={option} value={option}>
              {option === 'ALL' ? 'All statuses' : option}
            </option>
          ))}
        </select>
        {batchesQuery.data ? (
          <span className="text-sm text-muted">{batchesQuery.data.total} total</span>
        ) : null}
      </div>

      {errorMessage ? <ErrorState message={errorMessage} /> : null}
      {batchesQuery.isLoading ? (
        <LoadingState label="Loading batches…" />
      ) : batchesQuery.data ? (
        <>
          <BatchQueue batches={batchesQuery.data.items} />
          <div className="flex items-center justify-between">
            <button
              className="inline-flex items-center gap-1 rounded-lg border border-border px-3 py-2 text-sm disabled:opacity-40"
              disabled={page <= 1}
              onClick={() => setPage((value) => Math.max(1, value - 1))}
              type="button"
            >
              <ChevronLeft aria-hidden="true" className="size-4" />
              Previous
            </button>
            <span className="text-sm text-muted">
              Page {page} of {totalPages}
            </span>
            <button
              className="inline-flex items-center gap-1 rounded-lg border border-border px-3 py-2 text-sm disabled:opacity-40"
              disabled={page >= totalPages}
              onClick={() => setPage((value) => value + 1)}
              type="button"
            >
              Next
              <ChevronRight aria-hidden="true" className="size-4" />
            </button>
          </div>
        </>
      ) : null}
    </div>
  )
}

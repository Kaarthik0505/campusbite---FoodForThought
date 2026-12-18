'use client'

import Link from 'next/link'
import { useParams } from 'next/navigation'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft } from 'lucide-react'
import { BatchDecisionActions } from '@/components/restaurant/BatchDecisionActions'
import { BatchDetail } from '@/components/restaurant/BatchDetail'
import { PreparationStatusControl } from '@/components/restaurant/PreparationStatusControl'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { useRestaurantEvents } from '@/hooks/useRestaurantEvents'
import { restaurantApi, restaurantQueryKeys } from '@/services/api/restaurant'
import { ApiError } from '@/services/api/client'
import { useAuthStore } from '@/store/useAuthStore'

export default function RestaurantBatchDetailPage() {
  const params = useParams<{ batchId: string }>()
  const batchId = Number(params.batchId)
  const accessToken = useAuthStore((state) => state.accessToken)

  const batchQuery = useQuery({
    queryKey: restaurantQueryKeys.batch(batchId),
    queryFn: () => restaurantApi.getBatch(accessToken as string, batchId),
    enabled: Boolean(accessToken) && Number.isFinite(batchId),
    retry: (failureCount, error) =>
      !(error instanceof ApiError && error.status === 404) && failureCount < 2,
  })

  const batch = batchQuery.data
  const orderIds = batch?.orders.map((order) => order.id) ?? []
  useRestaurantEvents(
    Number.isFinite(batchId) ? batchId : undefined,
    orderIds,
  )
  const errorMessage =
    batchQuery.error instanceof ApiError && batchQuery.error.status === 404
      ? 'This batch does not exist or belongs to a different restaurant.'
      : batchQuery.error instanceof ApiError && typeof batchQuery.error.detail === 'string'
        ? batchQuery.error.detail
        : batchQuery.error
          ? 'Unable to load this batch.'
          : null

  return (
    <div className="space-y-6">
      <div>
        <Link
          className="inline-flex items-center gap-2 text-sm font-medium text-muted hover:text-foreground"
          href="/restaurant/batches"
        >
          <ArrowLeft aria-hidden="true" className="size-4" />
          Batch queue
        </Link>
        <h1 className="mt-2 text-3xl font-bold tracking-tight">Batch details</h1>
      </div>

      {errorMessage ? <ErrorState message={errorMessage} /> : null}
      {batchQuery.isLoading ? <LoadingState label="Loading batch…" /> : null}
      {batch ? (
        <>
          <div className="grid gap-4 lg:grid-cols-2">
            <BatchDecisionActions batch={batch} />
            <PreparationStatusControl batch={batch} />
          </div>
          <BatchDetail batch={batch} />
        </>
      ) : null}
    </div>
  )
}

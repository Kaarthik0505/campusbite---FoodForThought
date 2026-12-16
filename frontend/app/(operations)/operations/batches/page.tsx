'use client'

import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { useAuthStore } from '@/store/useAuthStore'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { ApiError } from '@/services/api/client'
import { operationsApi, operationsQueryKeys } from '@/services/api/operations'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'
import type { Role, OperationsBatch } from '@/types/api'

export default function OperationsBatchesPage() {
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)

  const query = useQuery({
    queryKey: operationsQueryKeys.batches('ALL', 1),
    queryFn: () => operationsApi.listBatches(accessToken as string, { page: 1, pageSize: 20 }),
    enabled: Boolean(accessToken),
  })

  const error = query.error
  const errorMessage =
    error instanceof ApiError && typeof error.detail === 'string'
      ? error.detail
      : error
        ? 'Unable to load batches.'
        : null

  if (errorMessage) return <ErrorState message={errorMessage} />
  if (query.isLoading || !query.data)
    return <LoadingState label="Loading batches…" />

  const batches: OperationsBatch[] = query.data

  return (
    <WorkspaceShell role={user?.role as Role}>
      <div className="space-y-6">
        <div>
          <p className="text-sm font-medium text-primary">Operations workspace</p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight">Batch queue</h1>
          <p className="mt-2 text-sm leading-6 text-muted">
            View all delivery batches across campuses.
          </p>
        </div>

        <section>
          <h2 className="text-lg font-semibold">Batches</h2>
          {batches.length === 0 ? (
            <EmptyState
              title="No batches"
              description="There are no delivery batches in the system yet."
            />
          ) : (
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {batches.map((batch: OperationsBatch) => (
                <li key={batch.id} className="rounded-xl border border-border bg-card p-4">
                  <Link className="block" href={`/operations/batches/${batch.id}`}>
                    <h3 className="font-semibold">Batch {batch.id}</h3>
                    <p className="text-sm text-muted">
                      Status: {batch.status}
                    </p>
                    <p className="text-sm text-muted">
                      Charge: {batch.total_delivery_charge}
                    </p>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </WorkspaceShell>
  )
}

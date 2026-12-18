'use client'

import { useQuery } from '@tanstack/react-query'
import { useAuthStore } from '@/store/useAuthStore'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { ApiError } from '@/services/api/client'
import { operationsApi, operationsQueryKeys } from '@/services/api/operations'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'
import type { Role, OperationsOverview } from '@/types/api'

export default function OperationsDashboardPage() {
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)

  const query = useQuery({
    queryKey: operationsQueryKeys.overview,
    queryFn: () => operationsApi.overview(accessToken as string),
    enabled: Boolean(accessToken),
  })

  const error = query.error
  const errorMessage =
    error instanceof ApiError && typeof error.detail === 'string'
      ? error.detail
      : error
        ? 'Unable to load operations overview.'
        : null

  if (errorMessage) return <ErrorState message={errorMessage} />
  if (query.isLoading || !query.data)
    return <LoadingState label="Loading operations overview…" />

  const overview: OperationsOverview = query.data

  return (
    <WorkspaceShell role={user?.role as Role}>
      <div className="space-y-6">
        <div>
          <p className="text-sm font-medium text-primary">Operations workspace</p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight">Operations dashboard</h1>
          <p className="mt-2 text-sm leading-6 text-muted">
            Monitor batches, delivery assignments, and pickups across all campuses.
          </p>
        </div>

        <section>
          <h2 className="text-lg font-semibold">Overview</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-border bg-card p-4">
              <p className="text-xs font-semibold text-muted uppercase">Campuses</p>
              <p className="mt-1 text-2xl font-bold">{overview.campus_count}</p>
            </div>
            <div className="rounded-xl border border-border bg-card p-4">
              <p className="text-xs font-semibold text-muted uppercase">Batches</p>
              <p className="mt-1 text-2xl font-bold">{overview.batch_count}</p>
            </div>
            <div className="rounded-xl border border-border bg-card p-4">
              <p className="text-xs font-semibold text-muted uppercase">Assignments</p>
              <p className="mt-1 text-2xl font-bold">{overview.assignment_count}</p>
            </div>
            <div className="rounded-xl border border-border bg-card p-4">
              <p className="text-xs font-semibold text-muted uppercase">Orders</p>
              <p className="mt-1 text-2xl font-bold">{overview.order_count}</p>
            </div>
          </div>
        </section>

        <section>
          <h2 className="text-lg font-semibold">Batch statuses</h2>
          {Object.entries(overview.batch_status_counts).length === 0 ? (
            <EmptyState
              title="No batches"
              description="There are no delivery batches in the system yet."
            />
          ) : (
            <ul className="space-y-2">
              {Object.entries(overview.batch_status_counts as Record<string, number>).map(([status, count]) => (
                <li key={status} className="flex items-center justify-between p-2 rounded-lg border border-border bg-background">
                  <span className="text-sm">{status}</span>
                  <span className="text-sm font-medium">{count}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </WorkspaceShell>
  )
}

'use client'

import Link from 'next/link'
import { useParams } from 'next/navigation'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useAuthStore } from '@/store/useAuthStore'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { ApiError } from '@/services/api/client'
import {
  operationsApi,
  operationsQueryKeys,
} from '@/services/api/operations'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'
import type { Role, OperationsBatchDetail } from '@/types/api'

export default function OperationsBatchDetailPage() {
  const params = useParams<{ batchId: string }>()
  const batchId = Number(params.batchId)
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const queryClient = useQueryClient()

  const batchQuery = useQuery({
    queryKey: operationsQueryKeys.batch(batchId),
    queryFn: () => operationsApi.getBatch(accessToken as string, batchId),
    enabled: Boolean(accessToken) && Number.isFinite(batchId),
  })

  const createAssignmentMutation = useMutation({
    mutationFn: (body: { partner_name: string; partner_phone: string }) =>
      operationsApi.createAssignment(accessToken as string, batchId, body),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batch(batchId) })
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batches('ALL', 1) })
    },
  })

  const dispatchMutation = useMutation({
    mutationFn: () => operationsApi.dispatch(accessToken as string, batchId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batch(batchId) })
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batches('ALL', 1) })
    },
  })

  const arrivalMutation = useMutation({
    mutationFn: () => operationsApi.arrival(accessToken as string, batchId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batch(batchId) })
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batches('ALL', 1) })
    },
  })

  const error = batchQuery.error
  const errorMessage =
    error instanceof ApiError && typeof error.detail === 'string'
      ? error.detail
      : error
        ? 'Unable to load batch.'
        : null

  if (errorMessage) return <ErrorState message={errorMessage} />
  if (batchQuery.isLoading) return <LoadingState label="Loading batch…" />
  if (!batchQuery.data) return null

  const batch: OperationsBatchDetail = batchQuery.data
  const hasAssignment = batch.assignment_id != null
  const canDispatch =
    batch.status === 'READY' && hasAssignment && batch.assignment_status === 'ASSIGNED'
  const canArrive = batch.status === 'DISPATCHED'

  return (
    <WorkspaceShell role={user?.role as Role}>
      <div className="space-y-6">
        <div>
          <Link
            className="inline-flex items-center gap-2 text-sm font-medium text-muted hover:text-foreground"
            href="/operations/batches"
          >
            ← Back to batch queue
          </Link>
          <h1 className="mt-2 text-3xl font-bold tracking-tight">Batch {batch.id}</h1>
          <p className="mt-2 text-sm leading-6 text-muted">
            Status: {batch.status} &bull; Pickup point: {batch.pickup_point_name}
          </p>
        </div>

        <section>
          <h2 className="text-lg font-semibold">Delivery assignment</h2>
          {hasAssignment ? (
            <div className="space-y-2">
              <p className="text-sm">
                Partner: {batch.partner_name} &bull; {batch.partner_phone}
              </p>
              <p className="text-sm text-muted">
                Status: {batch.assignment_status}
              </p>
            </div>
          ) : (
            <div className="space-y-2">
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  const formData = new FormData(e.currentTarget)
                  void createAssignmentMutation.mutate({
                    partner_name: formData.get('partner_name') as string,
                    partner_phone: formData.get('partner_phone') as string,
                  })
                }}
                className="flex flex-col sm:flex-row gap-2 max-w-md"
              >
                <input
                  name="partner_name"
                  placeholder="Partner name"
                  required
                  className="flex-1 rounded-lg border border-border px-3 py-2 text-sm"
                />
                <input
                  name="partner_phone"
                  placeholder="Partner phone"
                  required
                  className="flex-1 rounded-lg border border-border px-3 py-2 text-sm"
                />
                <button
                  type="submit"
                  disabled={createAssignmentMutation.isPending}
                  className="rounded-lg border border-border bg-primary text-primary-foreground px-4 py-2 text-sm hover:bg-primary/90 disabled:opacity-50"
                >
                  {createAssignmentMutation.isPending ? 'Assigning…' : 'Assign partner'}
                </button>
              </form>
            </div>
          )}
        </section>

        <section>
          <h2 className="text-lg font-semibold">Delivery actions</h2>
          <div className="flex gap-3">
            {canDispatch ? (
              <button
                disabled={dispatchMutation.isPending}
                className="inline-flex items-center gap-2 rounded-lg border border-border bg-primary text-primary-foreground px-4 py-2 text-sm hover:bg-primary/90 disabled:opacity-50"
                onClick={() => void dispatchMutation.mutate()}
              >
                {dispatchMutation.isPending ? 'Dispatching…' : 'Dispatch'}
              </button>
            ) : null}
            {canArrive ? (
              <button
                disabled={arrivalMutation.isPending}
                className="inline-flex items-center gap-2 rounded-lg border border-border bg-primary text-primary-foreground px-4 py-2 text-sm hover:bg-primary/90 disabled:opacity-50"
                onClick={() => void arrivalMutation.mutate()}
              >
                {arrivalMutation.isPending ? 'Arriving…' : 'Mark arrived'}
              </button>
            ) : null}
            {!canDispatch && !canArrive && hasAssignment ? (
              <span className="text-sm text-muted">No action available in current state.</span>
            ) : null}
            {!hasAssignment && batch.status === 'READY' ? (
              <span className="text-sm text-muted">
                Assign a delivery partner before dispatching.
              </span>
            ) : null}
          </div>
        </section>
      </div>
    </WorkspaceShell>
  )
}

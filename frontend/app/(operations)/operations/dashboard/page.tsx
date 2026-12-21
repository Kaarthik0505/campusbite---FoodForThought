'use client'

<<<<<<< HEAD
import { useCallback, useEffect, useState } from 'react'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
import { ApiError, operationsApi } from '@/services/api/client'
import { useCampusBiteWebSocket } from '@/services/websocket/client'
import { useAuthStore } from '@/store/useAuthStore'
import type {
  BatchStatus,
  DeliveryAssignmentRead,
  OperationsBatchRead,
  OperationsOverview,
} from '@/types/api'
import type { CampusBiteEvent } from '@/types/websocket'

export default function OperationsDashboardPage() {
  const accessToken = useAuthStore((state) => state.accessToken)
  const [overview, setOverview] = useState<OperationsOverview | null>(null)
  const [batches, setBatches] = useState<OperationsBatchRead[]>([])
  const [status, setStatus] = useState<BatchStatus | ''>('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [assignment, setAssignment] = useState<Record<number, string>>({})
  const [phones, setPhones] = useState<Record<number, string>>({})
  const [pickupOrderId, setPickupOrderId] = useState('')
  const [pickupOtp, setPickupOtp] = useState('')
  const [pickupQr, setPickupQr] = useState('')

  const load = useCallback(async () => {
    if (!accessToken) return
    setLoading(true)
    setError(null)
    try {
      const [nextOverview, nextBatches] = await Promise.all([
        operationsApi.overview(accessToken),
        operationsApi.batches(accessToken, status || undefined),
      ])
      setOverview(nextOverview)
      setBatches(nextBatches)
    } catch (caught) {
      setError(caught instanceof ApiError ? String(caught.detail) : 'Unable to load operations')
    } finally {
      setLoading(false)
    }
  }, [accessToken, status])

  useEffect(() => {
    const timer = setTimeout(() => void load(), 0)
    return () => clearTimeout(timer)
  }, [load])

  const { subscribe } = useCampusBiteWebSocket((event: CampusBiteEvent) => {
    if (
      event.event_type === 'batch.ready' ||
      event.event_type === 'batch.updated' ||
      event.event_type === 'delivery.assigned' ||
      event.event_type === 'delivery.dispatched' ||
      event.event_type === 'delivery.arrived' ||
      event.event_type === 'pickup.completed'
    ) {
      void load()
    }
  })

  useEffect(() => {
    subscribe({ action: 'subscribe', scope: 'role' })
  }, [subscribe])

  useEffect(() => {
    for (const batch of batches) {
      subscribe({
        action: 'subscribe',
        scope: 'batch',
        entity_id: batch.id,
      })
    }
  }, [batches, subscribe])

  const assign = async (batchId: number) => {
    if (!accessToken) return
    const partnerName = assignment[batchId]?.trim()
    const partnerPhone = phones[batchId]?.trim()
    if (!partnerName || !partnerPhone) {
      setError('Partner name and phone are required')
      return
    }
    try {
      await operationsApi.assign(accessToken, batchId, partnerName, partnerPhone)
      await load()
    } catch (caught) {
      setError(caught instanceof ApiError ? String(caught.detail) : 'Unable to assign delivery')
    }
  }

  const transition = async (
    batchId: number,
    action: 'dispatch' | 'in-transit' | 'arrive',
  ): Promise<DeliveryAssignmentRead | null> => {
    if (!accessToken) return null
    try {
      const result =
        action === 'dispatch'
          ? await operationsApi.dispatch(accessToken, batchId)
          : action === 'in-transit'
            ? await operationsApi.markInTransit(accessToken, batchId)
            : await operationsApi.arrive(accessToken, batchId)
      await load()
      return result
    } catch (caught) {
      setError(caught instanceof ApiError ? String(caught.detail) : 'Unable to update delivery')
      return null
    }
  }

  const verifyPickup = async () => {
    if (!accessToken) return
    const orderId = Number(pickupOrderId)
    if (!Number.isInteger(orderId) || orderId <= 0) {
      setError('A valid order ID is required')
      return
    }
    if ((pickupOtp !== '' && pickupQr !== '') || (pickupOtp === '' && pickupQr === '')) {
      setError('Provide exactly one OTP or QR credential')
      return
    }
    try {
      await operationsApi.verifyPickup(
        accessToken,
        orderId,
        pickupOtp ? { otp_code: pickupOtp } : { qr_token: pickupQr },
      )
      setPickupOtp('')
      setPickupQr('')
      await load()
    } catch (caught) {
      setError(caught instanceof ApiError ? String(caught.detail) : 'Unable to verify pickup')
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm font-medium text-primary">Member 3 workspace</p>
        <h1 className="mt-1 text-3xl font-bold tracking-tight">Operations dashboard</h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
          Global batch queues and simulated assignment, dispatch, and arrival workflows.
        </p>
      </div>

      {loading ? <LoadingState label="Loading operations data…" /> : null}
      {error ? <ErrorState message={error} /> : null}

      {overview ? (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          {[
            ['Total batches', overview.total_batches],
            ['Ready', overview.ready_for_assignment],
            ['Active', overview.active_deliveries],
            ['Arrived', overview.arrived_batches],
            ['Completed', overview.completed_batches],
          ].map(([label, value]) => (
            <div key={String(label)} className="rounded-lg border border-border p-3">
              <p className="text-xs text-muted">{label}</p>
              <p className="mt-1 text-2xl font-semibold">{value}</p>
            </div>
          ))}
        </div>
      ) : null}

      <label className="block text-sm">
        Filter by persisted status
        <select
          className="mt-1 block rounded border border-border bg-surface px-3 py-2"
          value={status}
          onChange={(event) => setStatus(event.target.value as BatchStatus | '')}
        >
          <option value="">All batches</option>
          {['READY', 'ASSIGNED', 'DISPATCHED', 'ARRIVED', 'COMPLETED'].map((value) => (
            <option key={value} value={value}>{value}</option>
          ))}
        </select>
      </label>

      {!loading && batches.length === 0 ? (
        <EmptyState title="No matching batches" description="No persisted batches match this filter." />
      ) : null}

      <section className="rounded-lg border border-border p-4">
        <h2 className="font-semibold">Order pickup verification</h2>
        <p className="mt-1 text-sm text-muted">
          Submit exactly one credential for the exact arrived order.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <input
            aria-label="Order ID"
            className="rounded border border-border px-3 py-2"
            inputMode="numeric"
            placeholder="Order ID"
            value={pickupOrderId}
            onChange={(event) => setPickupOrderId(event.target.value)}
          />
          <input
            aria-label="OTP"
            type="password"
            autoComplete="off"
            className="rounded border border-border px-3 py-2"
            placeholder="OTP"
            value={pickupOtp}
            onChange={(event) => setPickupOtp(event.target.value)}
          />
          <input
            aria-label="QR token"
            type="password"
            autoComplete="off"
            className="rounded border border-border px-3 py-2"
            placeholder="QR token"
            value={pickupQr}
            onChange={(event) => setPickupQr(event.target.value)}
          />
          <button
            type="button"
            className="rounded bg-primary px-3 py-2 text-sm text-white"
            onClick={() => void verifyPickup()}
          >
            Verify pickup
          </button>
        </div>
      </section>

      <div className="space-y-3">
        {batches.map((batch) => (
          <article key={batch.id} className="rounded-lg border border-border p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-semibold">Batch #{batch.id}</h2>
                <p className="text-sm text-muted">
                  Status {batch.status} · Campus {batch.campus_id} · Restaurant {batch.restaurant_id}
                </p>
              </div>
              {batch.status === 'READY' ? (
                <div className="flex flex-wrap gap-2">
                  <input
                    aria-label={`Partner name for batch ${batch.id}`}
                    className="rounded border border-border px-3 py-2"
                    placeholder="Partner name"
                    value={assignment[batch.id] ?? ''}
                    onChange={(event) =>
                      setAssignment((current) => ({
                        ...current,
                        [batch.id]: event.target.value,
                      }))
                    }
                  />
                  <input
                    aria-label={`Partner phone for batch ${batch.id}`}
                    className="rounded border border-border px-3 py-2"
                    placeholder="Partner phone"
                    value={phones[batch.id] ?? ''}
                    onChange={(event) =>
                      setPhones((current) => ({
                        ...current,
                        [batch.id]: event.target.value,
                      }))
                    }
                  />
                  <button
                    type="button"
                    className="rounded bg-primary px-3 py-2 text-sm text-white"
                    onClick={() => void assign(batch.id)}
                  >
                    Assign
                  </button>
                </div>
              ) : null}
              {batch.status === 'ASSIGNED' ? (
                <button
                  type="button"
                  className="rounded bg-primary px-3 py-2 text-sm text-white"
                  onClick={() => void transition(batch.id, 'dispatch')}
                >
                  Dispatch
                </button>
              ) : null}
              {batch.status === 'DISPATCHED' ? (
                <div className="flex items-center gap-2">
                  {batch.assignment_status === 'PICKED_UP' ? (
                    <button
                      type="button"
                      className="rounded bg-primary px-3 py-2 text-sm text-white"
                      onClick={() => void transition(batch.id, 'in-transit')}
                    >
                      Mark in transit
                    </button>
                  ) : batch.assignment_status === 'IN_TRANSIT' ? (
                    <span className="text-sm text-muted">In transit</span>
                  ) : null}
                  <button
                    type="button"
                    className="rounded bg-primary px-3 py-2 text-sm text-white"
                    onClick={() => void transition(batch.id, 'arrive')}
                  >
                    Mark arrived
                  </button>
                </div>
              ) : null}
            </div>
          </article>
        ))}
      </div>
    </div>
=======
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
>>>>>>> 3e886d1b61200c66f8e083713da35da0a749d665
  )
}

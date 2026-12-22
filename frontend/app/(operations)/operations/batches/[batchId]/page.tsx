'use client'

import Link from 'next/link'
import { useState } from 'react'
import { useParams } from 'next/navigation'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useAuthStore } from '@/store/useAuthStore'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { ApiError } from '@/services/api/client'
import {
  operationsApi,
  operationsQueryKeys,
} from '@/services/api/operations'
import { QrPickupScanner } from '@/components/operations/QrPickupScanner'
import type { Role, OperationsBatchDetail, FleetManifestRead } from '@/types/api'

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

  const trackingQuery = useQuery({
    queryKey: ['operations', 'tracking', batchId],
    queryFn: () => operationsApi.tracking(accessToken as string, batchId),
    enabled:
      Boolean(accessToken) &&
      Number.isSafeInteger(batchId) &&
      batchId > 0 &&
      Boolean(batchQuery.data && batchQuery.data.status !== 'READY'),
    retry: false,
    refetchInterval: (query) =>
      query.state.data?.status === 'PARTNER_ASSIGNED' ||
      query.state.data?.status === 'IN_TRANSIT'
        ? 5_000
        : false,
  })

  const manifestQuery = useQuery({
    queryKey: ['operations', 'fleet-manifest', batchId],
    queryFn: () => operationsApi.fleetManifest(accessToken as string, batchId),
    enabled: Boolean(accessToken) && batchQuery.data?.status === 'READY',
    retry: false,
  })

  const assignAllocationMutation = useMutation({
    mutationFn: (vehicleId: number) =>
      operationsApi.assignAllocation(accessToken as string, batchId, vehicleId),
    onSuccess: () => {
      void batchQuery.refetch()
      void trackingQuery.refetch()
      void manifestQuery.refetch()
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batches('ALL', 1) })
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.overview })
    },
  })
  const [selectedVehicleId, setSelectedVehicleId] = useState<number | null>(null)

  const dispatchMutation = useMutation({
    mutationFn: () => operationsApi.dispatch(accessToken as string, batchId),
    onSuccess: () => {
      void trackingQuery.refetch()
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batch(batchId) })
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batches('ALL', 1) })
    },
  })

  const arrivalMutation = useMutation({
    mutationFn: () => operationsApi.arrival(accessToken as string, batchId),
    onSuccess: () => {
      void trackingQuery.refetch()
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batch(batchId) })
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batches('ALL', 1) })
    },
  })

  const inTransitMutation = useMutation({
    mutationFn: () =>
      operationsApi.updateAssignmentStatus(accessToken as string, batchId, {
        status: 'IN_TRANSIT',
      }),
    onSuccess: () => {
      void trackingQuery.refetch()
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batch(batchId) })
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batches('ALL', 1) })
    },
  })

  const [pickupOrderId, setPickupOrderId] = useState('')
  const [pickupOtp, setPickupOtp] = useState('')
  const [pickupQr, setPickupQr] = useState('')
  const [showScanner, setShowScanner] = useState(false)
  const pickupMutation = useMutation({
    mutationFn: () => {
      const orderId = Number(pickupOrderId)
      if (!Number.isInteger(orderId) || orderId <= 0)
        throw new Error('A valid order ID is required.')
      if ((pickupOtp === '' && pickupQr === '') || (pickupOtp !== '' && pickupQr !== ''))
        throw new Error('Provide exactly one OTP or QR credential.')
      return operationsApi.verifyPickup(
        accessToken as string,
        orderId,
        pickupOtp ? { otp_code: pickupOtp } : { qr_token: pickupQr },
      )
    },
    onSuccess: () => {
      setPickupOrderId('')
      setPickupOtp('')
      setPickupQr('')
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batch(batchId) })
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batches('ALL', 1) })
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.overview })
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
    batch.status === 'ASSIGNED' &&
    hasAssignment &&
    batch.assignment_status === 'ASSIGNED' &&
    trackingQuery.data?.status === 'AWAITING_PICKUP'
  const canArrive =
    batch.status === 'DISPATCHED' && trackingQuery.data?.status === 'ARRIVED'
  const canMarkInTransit = batch.status === 'DISPATCHED' &&
    batch.assignment_status === 'PICKED_UP' &&
    trackingQuery.data?.status === 'AWAITING_PICKUP'
  const tracking = trackingQuery.data
  const manifest = manifestQuery.data as FleetManifestRead | undefined
  const manifestVehicleIds = new Set((manifest?.available_vehicles ?? []).map((vehicle) => vehicle.id))
  const activeVehicleId =
    selectedVehicleId !== null && manifestVehicleIds.has(selectedVehicleId)
      ? selectedVehicleId
      : manifest?.recommended_vehicle_id ?? null
  const displayOrders = manifest?.orders ?? batch.order_items ?? []
  const routeWaypoints = tracking?.route_waypoints ?? []
  const routeLatitudes = routeWaypoints.map((point) => point.latitude)
  const routeLongitudes = routeWaypoints.map((point) => point.longitude)
  const minLatitude = routeLatitudes.length ? Math.min(...routeLatitudes) : 0
  const maxLatitude = routeLatitudes.length ? Math.max(...routeLatitudes) : 1
  const minLongitude = routeLongitudes.length ? Math.min(...routeLongitudes) : 0
  const maxLongitude = routeLongitudes.length ? Math.max(...routeLongitudes) : 1
  const latitudeSpan = Math.max(maxLatitude - minLatitude, 0.000001)
  const longitudeSpan = Math.max(maxLongitude - minLongitude, 0.000001)
  const mapPoint = (latitude: number, longitude: number) => ({
    x: 24 + ((longitude - minLongitude) / longitudeSpan) * 272,
    y: 136 - ((latitude - minLatitude) / latitudeSpan) * 112,
  })
  const routePoints = routeWaypoints
    .map((point) => {
      const mapped = mapPoint(point.latitude, point.longitude)
      return `${mapped.x},${mapped.y}`
    })
    .join(' ')
  const currentLocation =
    tracking?.current_latitude != null && tracking.current_longitude != null
      ? mapPoint(
          Number(tracking.current_latitude),
          Number(tracking.current_longitude),
        )
      : null

  return (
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
              <p className="text-sm font-semibold">
                Vehicle: {batch.vehicle_name ?? `Vehicle #${batch.vehicle_id}`}
                {batch.vehicle_type ? ` · ${batch.vehicle_type.replaceAll('_', ' ')}` : ''}
              </p>
              <p className="text-sm text-muted">
                Status: {batch.assignment_status}
              </p>
            </div>
          ) : batch.status === 'READY' ? (
            <div className="mt-3 max-w-md rounded-xl border border-border bg-card p-4">
              {manifestQuery.isLoading ? (
                <p className="text-sm text-muted">Calculating the read-only batch recommendation…</p>
              ) : manifestQuery.isError ? (
                <p className="text-sm text-destructive" role="alert">
                  Unable to load the batch manifest. Refresh to try again.
                </p>
              ) : manifest ? (
                <>
                  {manifest.recommendation_reason ? (
                    <p className="text-sm text-muted" role="status">
                      {manifest.recommendation_reason}
                    </p>
                  ) : (
                    <fieldset className="space-y-2">
                      <legend className="text-sm font-semibold">
                        Select an available fitting vehicle
                      </legend>
                      {manifest.available_vehicles.map((vehicle) => (
                        <label
                          className="flex items-start gap-2 rounded-lg border border-border p-2 text-sm"
                          key={vehicle.id}
                        >
                          <input
                            checked={activeVehicleId === vehicle.id}
                            name="fleet-vehicle"
                            onChange={() => setSelectedVehicleId(vehicle.id)}
                            type="radio"
                          />
                          <span>
                            <span className="font-semibold">
                              {vehicle.name} · {vehicle.vehicle_type.replaceAll('_', ' ')}
                              {vehicle.id === manifest.recommended_vehicle_id ? ' · recommended' : ''}
                            </span>
                            <span className="block text-xs text-muted">
                              Used {vehicle.used_capacity}/{vehicle.max_item_capacity} load units ·{' '}
                              {vehicle.remaining_capacity} remaining
                            </span>
                          </span>
                        </label>
                      ))}
                      <button
                        type="button"
                        className="mt-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-50"
                        disabled={assignAllocationMutation.isPending || activeVehicleId === null}
                        onClick={() => {
                          if (activeVehicleId !== null) {
                            assignAllocationMutation.mutate(activeVehicleId)
                          }
                        }}
                      >
                        {assignAllocationMutation.isPending ? 'Assigning…' : 'Assign vehicle'}
                      </button>
                    </fieldset>
                  )}
                  {manifestQuery.isError ? null : (
                    <button
                      className="mt-2 rounded-lg border border-border px-3 py-1 text-xs"
                      onClick={() => void manifestQuery.refetch()}
                      type="button"
                    >
                      Refresh availability
                    </button>
                  )}
                </>
              ) : null}
              {assignAllocationMutation.error ? (
                <p className="mt-3 text-sm text-destructive" role="alert">
                  {assignAllocationMutation.error instanceof ApiError &&
                  typeof assignAllocationMutation.error.detail === 'string'
                    ? assignAllocationMutation.error.detail
                    : 'The selected vehicle is no longer available. Refresh the recommendation.'}
                </p>
              ) : null}
            </div>
          ) : (
            <p className="mt-3 text-sm text-muted">Waiting for fleet allocation.</p>
          )}
        </section>

        <section>
          <h2 className="text-lg font-semibold">Fleet allocation and tracking</h2>
          {batch.vehicle_name ? (
            <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-muted">Vehicle</dt>
                <dd className="font-semibold">{batch.vehicle_name}</dd>
              </div>
              <div>
                <dt className="text-muted">Vehicle type</dt>
                <dd className="font-semibold">{batch.vehicle_type}</dd>
              </div>
              <div>
                <dt className="text-muted">Vehicle capacity</dt>
                <dd className="font-semibold">{batch.vehicle_capacity} load units</dd>
              </div>
              <div>
                <dt className="text-muted">Assigned items</dt>
                <dd className="font-semibold">{batch.item_count}</dd>
              </div>
              <div>
                <dt className="text-muted">Assigned orders</dt>
                <dd className="font-semibold">{batch.order_count ?? 0}</dd>
              </div>
              <div>
                <dt className="text-muted">Used capacity</dt>
                <dd className="font-semibold">{batch.used_capacity ?? 0} load units</dd>
              </div>
              <div>
                <dt className="text-muted">Remaining capacity</dt>
                <dd className="font-semibold">{batch.remaining_capacity ?? 0} load units</dd>
              </div>
            </dl>
          ) : (
            <p className="mt-3 text-sm text-muted">
              No fleet vehicle is assigned to this batch.
            </p>
          )}
          {trackingQuery.isError ? (
            <p className="mt-3 text-sm text-destructive" role="alert">
              Fleet tracking could not be loaded or refreshed.
            </p>
          ) : null}
          {trackingQuery.isLoading && batch.status !== 'READY' ? (
            <p className="mt-3 text-sm text-muted">Loading committed fleet tracking…</p>
          ) : null}

          {displayOrders.length > 0 ? (
            <div className="mt-4">
              <h3 className="text-sm font-semibold">Orders and food items</h3>
              <div className="mt-2 space-y-2">
              {displayOrders.map((order) => (
                  <div
                    className="rounded-lg border border-border bg-card p-3"
                    key={order.order_id}
                  >
                    <p className="text-sm font-semibold">
                      Order #{order.order_id} · {order.item_count} items
                    </p>
                    <ul className="mt-1 text-xs text-muted">
                      {order.items.map((item) => (
                        <li key={`${order.order_id}-${item.menu_item_id}`}>
                          {item.quantity} × {item.name}
                          {'fulfillable' in item && !item.fulfillable ? ' · not carried' : ''}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
          ) : null}

          {manifest?.aggregate_items.length ? (
            <div className="mt-4 rounded-lg border border-border bg-card p-3">
              <h3 className="text-sm font-semibold">Aggregated fulfillable quantities</h3>
              <ul className="mt-2 space-y-1 text-xs text-muted">
                {manifest.aggregate_items.map((item) => (
                  <li key={item.menu_item_id}>
                    {item.quantity} × {item.name} · {item.total_load} load units
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {tracking ? (
            <div className="mt-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span className="font-semibold">
                  Route stage: {tracking.route_milestone.replaceAll('_', ' ')}
                </span>
                <span>Progress: {tracking.route_progress}%</span>
              </div>
              <p className="text-xs text-muted">
                Fleet status: {tracking.status.replaceAll('_', ' ')}
              </p>
              <div className="h-2 overflow-hidden rounded-full bg-muted/30">
                <div
                  className="h-full bg-primary transition-[width]"
                  style={{ width: `${tracking.route_progress}%` }}
                />
              </div>
              {routePoints ? (
                <>
                <p className="text-xs font-semibold text-muted">
                  Simulated route only · no live GPS or road routing
                  {tracking.route_is_schematic ? ' · schematic locations' : ''}
                </p>
                <svg
                  aria-label="Simulated vehicle route"
                  className="h-40 w-full rounded-xl border border-border bg-card"
                  viewBox="0 0 320 160"
                >
                  <polyline
                    fill="none"
                    points={routePoints}
                    stroke="currentColor"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth="4"
                  />
                  {tracking.pickup_latitude != null &&
                  tracking.pickup_longitude != null ? (
                    (() => {
                      const pickup = mapPoint(
                        Number(tracking.pickup_latitude),
                        Number(tracking.pickup_longitude),
                      )
                      return (
                        <>
                          <circle cx={pickup.x} cy={pickup.y} fill="#16a34a" r="6" />
                          <text x={pickup.x + 8} y={pickup.y + 4} fill="currentColor" fontSize="8">
                            Restaurant
                          </text>
                        </>
                      )
                    })()
                  ) : null}
                  {tracking.hub_latitude != null &&
                  tracking.hub_longitude != null ? (
                    (() => {
                      const hub = mapPoint(
                        Number(tracking.hub_latitude),
                        Number(tracking.hub_longitude),
                      )
                      return (
                        <>
                          <circle cx={hub.x} cy={hub.y} fill="#f97316" r="7" />
                          <text x={hub.x + 9} y={hub.y + 4} fill="currentColor" fontSize="8">
                            Operations hub
                          </text>
                        </>
                      )
                    })()
                  ) : null}
                  {tracking.destination_latitude != null &&
                  tracking.destination_longitude != null ? (
                    (() => {
                      const destination = mapPoint(
                        Number(tracking.destination_latitude),
                        Number(tracking.destination_longitude),
                      )
                      return (
                        <>
                          <circle cx={destination.x} cy={destination.y} fill="#dc2626" r="7" />
                          <text x={destination.x + 9} y={destination.y + 4} fill="currentColor" fontSize="8">
                            Campus pickup
                          </text>
                        </>
                      )
                    })()
                  ) : null}
                  {currentLocation ? (
                    <>
                      <circle
                        cx={currentLocation.x}
                        cy={currentLocation.y}
                        fill="#2563eb"
                        r="6"
                      />
                      <text
                        x={currentLocation.x + 8}
                        y={currentLocation.y - 8}
                        fill="currentColor"
                        fontSize="8"
                      >
                        {batch.vehicle_type ?? 'Vehicle'}
                      </text>
                    </>
                  ) : null}
                </svg>
                </>
              ) : (
                <p className="rounded-lg border border-border p-3 text-sm text-muted" role="status">
                  Route locations are not available yet.
                </p>
              )}
              <dl className="grid gap-2 text-xs text-muted sm:grid-cols-2">
                <div>
                  <dt>Current position</dt>
                  <dd>
                    {tracking.current_latitude == null || tracking.current_longitude == null
                      ? 'Not available'
                      : `${tracking.current_latitude}, ${tracking.current_longitude}`}
                  </dd>
                </div>
                <div>
                  <dt>Destination</dt>
                  <dd>
                    {tracking.destination_latitude == null ||
                    tracking.destination_longitude == null
                      ? 'Not configured'
                      : `${tracking.destination_latitude}, ${tracking.destination_longitude}`}
                  </dd>
                </div>
                <div className="sm:col-span-2">
                  <dt>Last location update</dt>
                  <dd>
                    {tracking.last_location_update_at
                      ? new Date(tracking.last_location_update_at).toLocaleString()
                      : 'Not updated'}
                  </dd>
                </div>
              </dl>
            </div>
          ) : null}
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
            {canMarkInTransit ? (
              <button
                disabled={inTransitMutation.isPending}
                className="inline-flex items-center gap-2 rounded-lg border border-border bg-primary text-primary-foreground px-4 py-2 text-sm hover:bg-primary/90 disabled:opacity-50"
                onClick={() => void inTransitMutation.mutate()}
              >
                {inTransitMutation.isPending ? 'Updating…' : 'Mark in transit'}
              </button>
            ) : null}
            {!canDispatch && !canArrive && hasAssignment ? (
              <span className="text-sm text-muted">No action available in current state.</span>
            ) : null}
            {!hasAssignment && batch.status === 'READY' ? (
              <span className="text-sm text-muted">
                Assign a compatible fleet vehicle before dispatching.
              </span>
            ) : null}
            {dispatchMutation.error ? (
              <p className="basis-full text-sm text-destructive" role="alert">
                {dispatchMutation.error instanceof ApiError &&
                typeof dispatchMutation.error.detail === 'string'
                  ? dispatchMutation.error.detail
                  : dispatchMutation.error.message}
              </p>
            ) : null}
            {arrivalMutation.error ? (
              <p className="basis-full text-sm text-destructive" role="alert">
                {arrivalMutation.error instanceof ApiError &&
                typeof arrivalMutation.error.detail === 'string'
                  ? arrivalMutation.error.detail
                  : arrivalMutation.error.message}
              </p>
            ) : null}
            {inTransitMutation.error ? (
              <p className="basis-full text-sm text-destructive" role="alert">
                {inTransitMutation.error instanceof ApiError &&
                typeof inTransitMutation.error.detail === 'string'
                  ? inTransitMutation.error.detail
                  : inTransitMutation.error.message}
              </p>
            ) : null}
          </div>
        </section>

        {batch.status === 'COMPLETED' ? (
          <section className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-sm font-medium text-emerald-900" role="status">
            All pickups completed! Every order in this batch has been collected.
          </section>
        ) : null}

        {batch.status === 'ARRIVED' ? (
          <section>
            <div className="flex items-center justify-between max-w-sm mb-2">
              <h2 className="text-lg font-semibold">Verify pickup</h2>
              <button
                type="button"
                onClick={() => setShowScanner((prev) => !prev)}
                className="rounded-lg border border-border bg-card px-3 py-1.5 text-xs font-semibold hover:bg-muted/40"
              >
                {showScanner ? 'Close scanner' : 'Scan QR'}
              </button>
            </div>
            {showScanner ? (
              <div className="mb-3">
                <QrPickupScanner
                  onScan={(orderId, qrToken) => {
                    setPickupOrderId(orderId)
                    setPickupOtp('')
                    setPickupQr(qrToken)
                    setShowScanner(false)
                  }}
                />
              </div>
            ) : null}
            <form
              className="mt-3 flex flex-col gap-2 max-w-md"
              onSubmit={(event) => {
                event.preventDefault()
                void pickupMutation.mutate()
              }}
            >
              <input
                value={pickupOrderId}
                onChange={(event) => setPickupOrderId(event.target.value)}
                inputMode="numeric"
                placeholder="Order ID"
                className="rounded-lg border border-border px-3 py-2 text-sm"
              />
              <input
                value={pickupOtp}
                onChange={(event) => setPickupOtp(event.target.value)}
                placeholder="OTP"
                type="password"
                className="rounded-lg border border-border px-3 py-2 text-sm"
              />
              <input
                value={pickupQr}
                onChange={(event) => setPickupQr(event.target.value)}
                placeholder="QR token"
                type="password"
                className="rounded-lg border border-border px-3 py-2 text-sm"
              />
              {pickupMutation.error ? (
                <p className="text-sm text-destructive">
                  {pickupMutation.error instanceof ApiError
                    ? String(pickupMutation.error.detail)
                    : pickupMutation.error.message}
                </p>
              ) : null}
              {pickupMutation.isSuccess ? (
                <p className="text-sm font-medium text-emerald-700" role="status">
                  Pickup verified! Order marked as collected.
                </p>
              ) : null}
              <button
                type="submit"
                disabled={pickupMutation.isPending}
                className="rounded-lg border border-border bg-primary text-primary-foreground px-4 py-2 text-sm disabled:opacity-50"
              >
                {pickupMutation.isPending ? 'Verifying…' : 'Verify pickup'}
              </button>
            </form>
          </section>
        ) : null}
      </div>
  )
}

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
import type { OperationsBatchDetail } from '@/types/api'

const DELIVERY_PARTNERS = [
  { name: 'Rohan Sharma', phone: '9876543210' },
  { name: 'Priya Nair', phone: '9876501234' },
  { name: 'Arjun Verma', phone: '9811223344' },
  { name: 'Sneha Patel', phone: '9822334455' },
]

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

  const inTransitMutation = useMutation({
    mutationFn: () =>
      operationsApi.updateAssignmentStatus(accessToken as string, batchId, {
        status: 'IN_TRANSIT',
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batch(batchId) })
      void queryClient.invalidateQueries({ queryKey: operationsQueryKeys.batches('ALL', 1) })
    },
  })

  const [pickupOrderId, setPickupOrderId] = useState('')
  const [pickupOtp, setPickupOtp] = useState('')
  const [pickupQr, setPickupQr] = useState('')
  const [showScanner, setShowScanner] = useState(false)
  const [partnerName, setPartnerName] = useState(DELIVERY_PARTNERS[0].name)
  const [partnerPhone, setPartnerPhone] = useState(DELIVERY_PARTNERS[0].phone)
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
    batch.status === 'ASSIGNED' && hasAssignment && batch.assignment_status === 'ASSIGNED'
  const canArrive = batch.status === 'DISPATCHED'
  const canMarkInTransit = batch.status === 'DISPATCHED' &&
    batch.assignment_status === 'PICKED_UP'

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
              <p className="text-sm">
                Partner: {batch.partner_name} &bull; {batch.partner_phone}
              </p>
              <p className="text-sm text-muted">
                Status: {batch.assignment_status}
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-2">
                {DELIVERY_PARTNERS.map((partner) => (
                  <button
                    key={partner.phone}
                    type="button"
                    onClick={() => {
                      setPartnerName(partner.name)
                      setPartnerPhone(partner.phone)
                    }}
                    className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                      partnerName === partner.name && partnerPhone === partner.phone
                        ? 'border-primary bg-primary/10 text-primary'
                        : 'border-border bg-card text-foreground hover:bg-muted/40'
                    }`}
                  >
                    {partner.name} ({partner.phone})
                  </button>
                ))}
              </div>
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  void createAssignmentMutation.mutate({
                    partner_name: partnerName,
                    partner_phone: partnerPhone,
                  })
                }}
                className="flex flex-col sm:flex-row gap-2 max-w-lg"
              >
                <input
                  name="partner_name"
                  placeholder="Partner name"
                  required
                  value={partnerName}
                  onChange={(e) => setPartnerName(e.target.value)}
                  className="flex-1 rounded-lg border border-border px-3 py-2 text-sm"
                />
                <input
                  name="partner_phone"
                  placeholder="Partner phone"
                  required
                  value={partnerPhone}
                  onChange={(e) => setPartnerPhone(e.target.value)}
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
              {createAssignmentMutation.error ? (
                <p className="text-sm text-destructive">
                  {createAssignmentMutation.error instanceof ApiError &&
                  typeof createAssignmentMutation.error.detail === 'string'
                    ? createAssignmentMutation.error.detail
                    : createAssignmentMutation.error.message}
                </p>
              ) : null}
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
                Assign a delivery partner before dispatching.
              </span>
            ) : null}
          </div>
        </section>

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

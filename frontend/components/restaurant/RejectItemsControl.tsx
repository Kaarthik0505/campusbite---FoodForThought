'use client'

import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Ban, Loader2, RotateCcw } from 'lucide-react'
import { ApiError } from '@/services/api/client'
import { restaurantApi } from '@/services/api/restaurant'
import { useAuthStore } from '@/store/useAuthStore'
import type { BatchDetail, BatchOrder } from '@/types/api'

function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError && typeof error.detail === 'string') return error.detail
  return fallback
}

export function RejectItemsControl({
  batch,
  order,
}: {
  batch: BatchDetail
  order: BatchOrder
}) {
  const accessToken = useAuthStore((state) => state.accessToken)
  const queryClient = useQueryClient()
  const [selected, setSelected] = useState<number[]>([])
  const [reason, setReason] = useState('')
  const [notice, setNotice] = useState<string | null>(null)

  const rejectMutation = useMutation({
    mutationFn: ({
      itemIds,
      rejectionReason,
    }: {
      itemIds: number[]
      rejectionReason: string
    }) =>
      restaurantApi.rejectItems(accessToken as string, batch.id, order.id, {
        itemIds,
        reason: rejectionReason,
        idempotencyKey: crypto.randomUUID(),
      }),
    onSuccess: (updated) => {
      const updatedOrder = updated.orders.find((entry) => entry.id == order.id)
      const failed = updatedOrder?.items.some(
        (item) => item.rejected_at != null && item.refund_status === 'FAILED',
      )
      setNotice(
        failed
          ? 'Rejection recorded, but the simulated refund failed. You can retry the refund.'
          : 'Rejection recorded and the refund was processed.',
      )
      setSelected([])
      setReason('')
      void queryClient.invalidateQueries({ queryKey: ['restaurant'] })
    },
  })

  const rejectable =
    (batch.status === 'SUBMITTED' ||
      batch.status === 'ACCEPTED' ||
      batch.status === 'PREPARING') &&
    order.payment_status === 'PAID' &&
    order.status !== 'CANCELLED'

  const activeItems = order.items.filter((item) => item.rejected_at == null)
  const failedItems = order.items.filter(
    (item) => item.rejected_at != null && item.refund_status === 'FAILED',
  )
  const allRejected = order.items.length > 0 && activeItems.length === 0

  const toggle = (itemId: number) =>
    setSelected((current) =>
      current.includes(itemId)
        ? current.filter((id) => id !== itemId)
        : [...current, itemId],
    )

  if (!rejectable && failedItems.length === 0 && !allRejected) return null

  return (
    <div className="mt-2 space-y-3">
      {allRejected ? (
        <p
          className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
          role="status"
        >
          {order.status === 'CANCELLED'
            ? 'All items rejected — the order was cancelled and the remaining balance was refunded.'
            : 'All items rejected — the full refund has not succeeded yet. Retry the refund below.'}
        </p>
      ) : null}

      {rejectable && activeItems.length > 0 ? (
        <fieldset className="rounded-lg border border-border p-3">
          <legend className="px-1 text-xs font-semibold text-muted">
            Reject unavailable items
          </legend>
          <ul className="space-y-2">
            {activeItems.map((item) => (
              <li key={item.id} className="flex items-start gap-2 text-sm">
                <input
                  aria-label={`Reject item ${item.name}`}
                  checked={selected.includes(item.id)}
                  className="mt-1"
                  id={`reject-item-${order.id}-${item.id}`}
                  onChange={() => toggle(item.id)}
                  type="checkbox"
                />
                <label
                  className="cursor-pointer"
                  htmlFor={`reject-item-${order.id}-${item.id}`}
                >
                  {item.quantity} × {item.name}
                </label>
              </li>
            ))}
          </ul>
          <label
            className="mt-3 block text-xs font-semibold text-muted"
            htmlFor={`rejection-reason-${order.id}`}
          >
            Reason (required)
          </label>
          <textarea
            className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
            id={`rejection-reason-${order.id}`}
            maxLength={500}
            onChange={(event) => setReason(event.target.value)}
            placeholder="Why is this item unavailable?"
            rows={2}
            value={reason}
          />
          {rejectMutation.error ? (
            <p
              className="mt-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800"
              role="alert"
            >
              {errorMessage(rejectMutation.error, 'The rejection could not be recorded.')}
            </p>
          ) : null}
          <button
            className="mt-2 inline-flex items-center gap-2 rounded-lg border border-red-300 px-3 py-2 text-xs font-semibold text-red-700 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-60"
            disabled={
              rejectMutation.isPending || selected.length === 0 || reason.trim().length === 0
            }
            onClick={() =>
              rejectMutation.mutate({
                itemIds: selected,
                rejectionReason: reason.trim(),
              })
            }
            type="button"
          >
            {rejectMutation.isPending ? (
              <Loader2 aria-hidden="true" className="size-3.5 animate-spin" />
            ) : (
              <Ban aria-hidden="true" className="size-3.5" />
            )}
            {rejectMutation.isPending ? 'Rejecting…' : 'Reject selected items'}
          </button>
        </fieldset>
      ) : null}

      {failedItems.length > 0 ? (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2">
          <p className="text-xs font-semibold text-red-900">Refund failed — retry needed</p>
          <ul className="mt-2 space-y-1">
            {failedItems.map((item) => (
              <li className="flex flex-wrap items-center justify-between gap-2 text-xs text-red-900" key={item.id}>
                <span>
                  {item.quantity} × {item.name}
                </span>
                <button
                  className="inline-flex items-center gap-1 rounded-md border border-red-300 px-2 py-1 font-semibold hover:bg-red-100 disabled:opacity-60"
                  disabled={rejectMutation.isPending}
                  onClick={() =>
                    rejectMutation.mutate({
                      itemIds: [item.id],
                      rejectionReason: item.rejection_reason ?? 'Refund retry',
                    })
                  }
                  type="button"
                >
                  <RotateCcw aria-hidden="true" className="size-3" />
                  Retry refund
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {notice ? (
        <p className="text-xs text-muted" role="status">
          {notice}
        </p>
      ) : null}
    </div>
  )
}

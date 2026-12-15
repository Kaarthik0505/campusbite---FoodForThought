'use client'

import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, X } from 'lucide-react'
import { ApiError } from '@/services/api/client'
import { restaurantApi } from '@/services/api/restaurant'
import { useAuthStore } from '@/store/useAuthStore'
import type { BatchDetail } from '@/types/api'

function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError && typeof error.detail === 'string') return error.detail
  return fallback
}

export function BatchDecisionActions({ batch }: { batch: BatchDetail }) {
  const accessToken = useAuthStore((state) => state.accessToken)
  const queryClient = useQueryClient()
  const [confirmingReject, setConfirmingReject] = useState(false)
  const [reason, setReason] = useState('')

  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: ['restaurant'] })

  const acceptMutation = useMutation({
    mutationFn: () => restaurantApi.acceptBatch(accessToken as string, batch.id),
    onSuccess: invalidate,
  })
  const rejectMutation = useMutation({
    mutationFn: () => restaurantApi.rejectBatch(accessToken as string, batch.id, reason.trim() || undefined),
    onSuccess: (data) => {
      setConfirmingReject(false)
      setReason('')
      void queryClient.setQueryData(['restaurant', 'batch', batch.id], data)
      return invalidate()
    },
  })

  const actionable = batch.status === 'CREATED' || batch.status === 'SUBMITTED'
  const pending = acceptMutation.isPending || rejectMutation.isPending
  const error = acceptMutation.error ?? rejectMutation.error

  if (!actionable) return null

  return (
    <div className="rounded-2xl border border-border bg-card p-5">
      <h3 className="text-sm font-semibold">Batch decision</h3>
      <p className="mt-1 text-sm text-muted">
        Accept to start preparation planning, or reject to cancel this batch and its orders.
      </p>
      {error ? (
        <p className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800" role="alert">
          {errorMessage(error, 'The action could not be completed.')}
        </p>
      ) : null}
      {confirmingReject ? (
        <form
          className="mt-3 space-y-3"
          onSubmit={(event) => {
            event.preventDefault()
            rejectMutation.mutate()
          }}
        >
          <label className="block text-sm font-medium">
            Reason (optional, not stored)
            <textarea
              className="mt-1 w-full rounded-lg border border-border px-3 py-2 text-sm outline-none focus:border-primary"
              onChange={(event) => setReason(event.target.value)}
              rows={2}
              value={reason}
            />
          </label>
          <div className="flex gap-2">
            <button
              className="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-60"
              disabled={pending}
              type="submit"
            >
              {rejectMutation.isPending ? 'Rejecting…' : 'Confirm reject'}
            </button>
            <button
              className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-background"
              onClick={() => setConfirmingReject(false)}
              type="button"
            >
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90 disabled:opacity-60"
            disabled={pending}
            onClick={() => acceptMutation.mutate()}
            type="button"
          >
            <Check aria-hidden="true" className="size-4" />
            {acceptMutation.isPending ? 'Accepting…' : 'Accept batch'}
          </button>
          <button
            className="inline-flex items-center gap-2 rounded-lg border border-red-300 px-4 py-2 text-sm font-semibold text-red-700 hover:bg-red-50 disabled:opacity-60"
            disabled={pending}
            onClick={() => setConfirmingReject(true)}
            type="button"
          >
            <X aria-hidden="true" className="size-4" />
            Reject
          </button>
        </div>
      )}
    </div>
  )
}

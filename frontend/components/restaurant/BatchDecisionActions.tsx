'use client'

import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check } from 'lucide-react'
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

  const acceptMutation = useMutation({
    mutationFn: () => restaurantApi.acceptBatch(accessToken as string, batch.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['restaurant'] })
    },
  })

  if (batch.status !== 'SUBMITTED') return null
  if (batch.preparation_items.length === 0) return null

  return (
    <div className="rounded-2xl border border-border bg-card p-5">
      <h3 className="text-sm font-semibold">Acknowledge batch</h3>
      <p className="mt-1 text-sm text-muted">
        Acknowledge this submitted batch to start preparation planning. Restaurants cannot reject
        finalized batches.
      </p>
      {acceptMutation.error ? (
        <p className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800" role="alert">
          {errorMessage(acceptMutation.error, 'The action could not be completed.')}
        </p>
      ) : null}
      <div className="mt-3 flex flex-wrap gap-2">
        <button
          className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90 disabled:opacity-60"
          disabled={acceptMutation.isPending}
          onClick={() => acceptMutation.mutate()}
          type="button"
        >
          <Check aria-hidden="true" className="size-4" />
          {acceptMutation.isPending ? 'Acknowledging…' : 'Acknowledge batch'}
        </button>
      </div>
    </div>
  )
}

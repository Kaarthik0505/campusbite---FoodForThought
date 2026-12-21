'use client'

import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ChefHat, PackageCheck } from 'lucide-react'
import { ApiError } from '@/services/api/client'
import { restaurantApi } from '@/services/api/restaurant'
import { useAuthStore } from '@/store/useAuthStore'
import type { BatchDetail } from '@/types/api'

function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError && typeof error.detail === 'string') return error.detail
  return fallback
}

export function PreparationStatusControl({ batch }: { batch: BatchDetail }) {
  const accessToken = useAuthStore((state) => state.accessToken)
  const queryClient = useQueryClient()

  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: ['restaurant'] })

  const prepareMutation = useMutation({
    mutationFn: () => restaurantApi.startPreparation(accessToken as string, batch.id),
    onSuccess: invalidate,
  })
  const readyMutation = useMutation({
    mutationFn: () => restaurantApi.markReady(accessToken as string, batch.id),
    onSuccess: invalidate,
  })

  const pending = prepareMutation.isPending || readyMutation.isPending
  const error = prepareMutation.error ?? readyMutation.error

  if (
    (batch.status !== 'ACCEPTED' && batch.status !== 'PREPARING') ||
    batch.preparation_items.length === 0
  ) {
    return null
  }

  return (
    <div className="rounded-2xl border border-border bg-card p-5">
      <h3 className="text-sm font-semibold">Preparation</h3>
      <p className="mt-1 text-sm text-muted">
        {batch.status === 'ACCEPTED'
          ? 'Start kitchen preparation to notify the campus pickup flow.'
          : 'Mark the batch ready when every item is packed and waiting at the pickup point.'}
      </p>
      {error ? (
        <p
          className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800"
          role="alert"
        >
          {errorMessage(error, 'The action could not be completed.')}
        </p>
      ) : null}
      <div className="mt-3">
        {batch.status === 'ACCEPTED' ? (
          <button
            className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90 disabled:opacity-60"
            disabled={pending}
            onClick={() => prepareMutation.mutate()}
            type="button"
          >
            <ChefHat aria-hidden="true" className="size-4" />
            {prepareMutation.isPending ? 'Starting…' : 'Start preparation'}
          </button>
        ) : (
          <button
            className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90 disabled:opacity-60"
            disabled={pending}
            onClick={() => readyMutation.mutate()}
            type="button"
          >
            <PackageCheck aria-hidden="true" className="size-4" />
            {readyMutation.isPending ? 'Marking ready…' : 'Mark ready for pickup'}
          </button>
        )}
      </div>
    </div>
  )
}

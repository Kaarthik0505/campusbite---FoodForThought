'use client'

import { useQuery } from '@tanstack/react-query'
import { healthQuery } from '@/services/api/client'

export function BackendHealthBadge() {
  const { data, isError, isPending } = useQuery({
    queryKey: ['backend', 'health'],
    queryFn: healthQuery,
    refetchInterval: 15_000,
    retry: 1,
  })
  const healthy = data?.status === 'ok' && data.database === 'ok'
  const label = isPending ? 'Checking backend' : healthy ? 'Backend online' : 'Backend unavailable'
  const color = healthy
    ? 'bg-emerald-100 text-emerald-800'
    : isPending
      ? 'bg-slate-100 text-slate-700'
      : 'bg-red-100 text-red-800'

  return (
    <span
      className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-xs font-medium ${color}`}
      aria-live="polite"
      title={isError ? 'Health request failed' : undefined}
    >
      <span className="size-2 rounded-full bg-current" />
      {label}
    </span>
  )
}

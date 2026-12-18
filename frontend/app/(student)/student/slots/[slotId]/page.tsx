'use client'

import Link from 'next/link'
import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'next/navigation'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Clock3, Users } from 'lucide-react'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
import { slotQueryKeys, slotsApi } from '@/services/api/client'
import { useCampusBiteWebSocket } from '@/services/websocket/client'
import { useAuthStore } from '@/store/useAuthStore'
import type { CampusBiteEvent } from '@/types/websocket'

export default function SlotDetailPage() {
  const params = useParams<{ slotId: string }>()
  const slotId = Number(params.slotId)
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const queryClient = useQueryClient()
  const [now, setNow] = useState(0)
  const [reminder, setReminder] = useState<{
    accessToken: string
    slotId: number
  } | null>(null)

  useEffect(() => {
    const interval = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(interval)
  }, [])

  const handleSocketEvent = useCallback(
    (event: CampusBiteEvent) => {
      if (event.event_type.startsWith('slot.')) {
        void queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
      }
      if (event.event_type === 'slot.reminder' && event.entity_id === String(slotId) && accessToken) {
        setReminder({ accessToken, slotId })
      }
    },
    [accessToken, queryClient, slotId],
  )
  const { status: socketStatus, subscribe } = useCampusBiteWebSocket(handleSocketEvent)

  useEffect(() => {
    if (
      socketStatus !== 'connected' ||
      user?.role !== 'STUDENT' ||
      !Number.isSafeInteger(slotId) ||
      slotId <= 0
    ) return
    subscribe({ action: 'subscribe', scope: 'slot', entity_id: slotId })
    void queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
  }, [queryClient, socketStatus, slotId, subscribe, user?.role])

  const slotQuery = useQuery({
    queryKey: slotQueryKeys.detail(user?.id ?? null, user?.campus_id ?? null, slotId),
    queryFn: () => slotsApi.get(accessToken ?? '', slotId),
    enabled: Boolean(
      accessToken &&
        user?.role === 'STUDENT' &&
        user.campus_id !== null &&
        Number.isSafeInteger(slotId),
    ),
    refetchInterval: 15_000,
  })

  const joinMutation = useMutation({
    mutationFn: () => slotsApi.join(accessToken ?? '', slotId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
    },
  })
  const leaveMutation = useMutation({
    mutationFn: () => slotsApi.leave(accessToken ?? '', slotId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
    },
  })

  if (!Number.isSafeInteger(slotId) || slotId <= 0) {
    return <ErrorState message="This slot link is not valid." />
  }
  if (slotQuery.isLoading) return <LoadingState label="Opening campus slot..." />
  if (slotQuery.isError || !slotQuery.data) {
    return (
      <div className="space-y-5">
        <Link className="inline-flex items-center gap-2 text-sm font-semibold text-primary" href="/student/slots">
          <ArrowLeft aria-hidden="true" className="size-4" />
          Back to slots
        </Link>
        <ErrorState message="We couldn't find this slot on your campus." />
      </div>
    )
  }

  const slot = slotQuery.data
  const canMutate = slot.status === 'OPEN'
  const remainingMs = Math.max(0, new Date(slot.expires_at).getTime() - now)
  const remaining = remainingMs
    ? `${Math.floor(remainingMs / 60000)}m ${Math.floor((remainingMs % 60000) / 1000)}s`
    : 'Closed'

  return (
    <div className="space-y-6">
      <Link className="inline-flex items-center gap-2 text-sm font-semibold text-primary" href="/student/slots">
        <ArrowLeft aria-hidden="true" className="size-4" />
        All campus slots
      </Link>
      <section className="rounded-[2rem] border border-border bg-card p-6 sm:p-8">
        {reminder?.accessToken === accessToken && reminder.slotId === slotId ? (
          <p className="mb-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950" role="status">
            This slot closes within the next 10 minutes.
          </p>
        ) : null}
        <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-primary">{slot.status}</span>
        <h1 className="mt-4 text-3xl font-bold">{slot.restaurant_name}</h1>
        <p className="mt-2 text-sm text-muted">{slot.cuisine_type}</p>
        <div className="mt-6 grid gap-4 sm:grid-cols-3">
          <div className="rounded-xl bg-background p-4">
            <p className="text-xs text-muted">Duration</p>
            <p className="mt-1 font-bold">{slot.duration_minutes} minutes</p>
          </div>
          <div className="rounded-xl bg-background p-4">
            <p className="text-xs text-muted">Remaining</p>
            <p className="mt-1 inline-flex items-center gap-2 font-bold"><Clock3 className="size-4" />{remaining}</p>
          </div>
          <div className="rounded-xl bg-background p-4">
            <p className="text-xs text-muted">Participants</p>
            <p className="mt-1 inline-flex items-center gap-2 font-bold"><Users className="size-4" />{slot.participant_count}</p>
          </div>
        </div>
        <div className="mt-6 flex flex-wrap gap-3">
          {slot.is_joined ? (
            <button
              className="rounded-lg border border-border px-4 py-2.5 text-sm font-bold disabled:opacity-50"
              disabled={!canMutate || leaveMutation.isPending}
              onClick={() => leaveMutation.mutate()}
              type="button"
            >
              {leaveMutation.isPending ? 'Leaving...' : 'Leave slot'}
            </button>
          ) : (
            <button
              className="rounded-lg bg-primary px-4 py-2.5 text-sm font-bold text-primary-foreground disabled:opacity-50"
              disabled={!canMutate || joinMutation.isPending}
              onClick={() => joinMutation.mutate()}
              type="button"
            >
              {joinMutation.isPending ? 'Joining...' : 'Join slot'}
            </button>
          )}
        </div>
        {slot.is_joined && canMutate ? (
          <Link
            className="mt-4 inline-flex rounded-lg bg-[#f28b45] px-4 py-2.5 text-sm font-bold text-[#2b261f] hover:bg-[#ffad69]"
            href={`/student/slots/${slotId}/order`}
          >
            Choose menu items
          </Link>
        ) : null}
        {!canMutate ? (
          <p className="mt-4 text-sm text-muted">This slot is closed. Joining and leaving are locked.</p>
        ) : null}
        {joinMutation.isError || leaveMutation.isError ? (
          <p className="mt-3 text-sm text-red-700">The participation change could not be completed.</p>
        ) : null}
      </section>
    </div>
  )
}

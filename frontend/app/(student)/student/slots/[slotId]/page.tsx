'use client'

import Link from 'next/link'
import { useCallback, useEffect, useState } from 'react'
import { useParams, useRouter } from 'next/navigation'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Clock3, Users } from 'lucide-react'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
import { slotQueryKeys, slotsApi } from '@/services/api/client'
import { useCampusBiteWebSocket } from '@/services/websocket/client'
import { useAuthStore } from '@/store/useAuthStore'
import { getCampusOutletHref } from '@/components/student/campusOutletNavigation'
import type { CampusBiteEvent } from '@/types/websocket'

export default function SlotDetailPage() {
  const params = useParams<{ slotId: string }>()
  const router = useRouter()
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
  const shouldOpenOutlet =
    slotQuery.data?.status === 'OPEN' && slotQuery.data.is_joined
  useEffect(() => {
    const slot = slotQuery.data
    if (shouldOpenOutlet && slot) {
      router.replace(getCampusOutletHref(slot.id, slot.restaurant_id))
    }
  }, [router, shouldOpenOutlet, slotQuery.data])

  const joinMutation = useMutation({
    mutationFn: () => slotsApi.join(accessToken ?? '', slotId),
    onSuccess: async (slot) => {
      await queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
      router.push(getCampusOutletHref(slot.id, slot.restaurant_id))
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
        <Link className="inline-flex items-center gap-2 text-sm font-semibold text-swiggy-orange" href="/student/slots">
          <ArrowLeft aria-hidden="true" className="size-4" />
          Back to slots
        </Link>
        <ErrorState message="We couldn't find this slot on your campus." />
      </div>
    )
  }

  const slot = slotQuery.data
  const canMutate = slot.status === 'OPEN'
  if (shouldOpenOutlet) return <LoadingState label="Opening your campus outlet..." />

  const remainingMs = Math.max(0, new Date(slot.expires_at).getTime() - now)
  const remaining =
    now === 0
      ? 'Calculating…'
      : remainingMs
        ? `${Math.floor(remainingMs / 60000)}m ${Math.floor((remainingMs % 60000) / 1000)}s`
        : 'Closed'

  return (
    <div className="space-y-6">
      <Link className="inline-flex items-center gap-2 text-sm font-semibold text-swiggy-orange" href="/student/slots">
        <ArrowLeft aria-hidden="true" className="size-4" />
        All campus slots
      </Link>
      <section className="rounded-2xl border border-swiggy-border bg-white p-5 shadow-[0_2px_8px_rgba(2,6,12,0.06)]">
        {reminder?.accessToken === accessToken && reminder.slotId === slotId ? (
          <p className="mb-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950" role="status">
            This slot closes within the next 10 minutes.
          </p>
        ) : null}
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h1 className="truncate text-2xl font-extrabold tracking-tight text-swiggy-ink">
              {slot.restaurant_name}
            </h1>
            <p className="mt-1 text-sm text-swiggy-muted">{slot.cuisine_type}</p>
          </div>
          <span className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-bold ${
            canMutate
              ? 'bg-swiggy-orange-soft text-swiggy-orange'
              : 'bg-swiggy-canvas text-swiggy-muted'
          }`}>
            {slot.status}
          </span>
        </div>
        <div className="mt-5 grid grid-cols-1 gap-3">
          <div className="flex items-center justify-between gap-3 rounded-xl bg-swiggy-canvas p-3.5">
            <p className="text-sm text-swiggy-muted">Duration</p>
            <p className="font-bold text-swiggy-ink">{slot.duration_minutes} minutes</p>
          </div>
          <div className="flex items-center justify-between gap-3 rounded-xl bg-swiggy-canvas p-3.5">
            <p className="text-sm text-swiggy-muted">Time remaining</p>
            <p className="inline-flex items-center gap-2 font-bold text-swiggy-ink">
              <Clock3 aria-hidden="true" className="size-4 text-swiggy-orange" />
              {remaining}
            </p>
          </div>
          <div className="flex items-center justify-between gap-3 rounded-xl bg-swiggy-canvas p-3.5">
            <p className="text-sm text-swiggy-muted">Participants</p>
            <p className="inline-flex items-center gap-2 font-bold text-swiggy-ink">
              <Users aria-hidden="true" className="size-4 text-swiggy-orange" />
              {slot.participant_count}
            </p>
          </div>
        </div>
        {slot.is_joined && canMutate ? (
          <Link
            className="mt-5 flex min-h-12 w-full items-center justify-center rounded-xl bg-swiggy-orange px-4 py-3 text-sm font-extrabold text-white transition hover:bg-swiggy-orange/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
            href={getCampusOutletHref(slot.id, slot.restaurant_id)}
          >
            Order Now
          </Link>
        ) : null}
        {!slot.is_joined && canMutate ? (
          <button
            className="mt-5 min-h-12 w-full rounded-xl bg-swiggy-orange px-4 py-3 text-sm font-extrabold text-white transition hover:bg-swiggy-orange/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange disabled:cursor-not-allowed disabled:opacity-60"
            disabled={joinMutation.isPending}
            onClick={() => joinMutation.mutate()}
            type="button"
          >
            {joinMutation.isPending ? 'Joining...' : 'Join Slot'}
          </button>
        ) : null}
        {slot.is_joined && canMutate ? (
          <button
            className="mt-3 min-h-11 w-full rounded-xl border border-swiggy-border px-4 py-2.5 text-sm font-semibold text-swiggy-muted transition hover:bg-swiggy-canvas focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange disabled:cursor-not-allowed disabled:opacity-50"
            disabled={leaveMutation.isPending}
            onClick={() => leaveMutation.mutate()}
            type="button"
          >
            {leaveMutation.isPending ? 'Leaving...' : 'Leave Slot'}
          </button>
        ) : null}
        {!canMutate ? (
          <p className="mt-4 rounded-xl bg-swiggy-canvas p-3 text-sm text-swiggy-muted">
            This slot is closed. Joining and leaving are locked.
          </p>
        ) : null}
        {joinMutation.isError || leaveMutation.isError ? (
          <p className="mt-3 text-sm text-red-700" role="alert">
            The participation change could not be completed.
          </p>
        ) : null}
      </section>
    </div>
  )
}

'use client'

import { useCallback, useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Clock3, Plus, Users } from 'lucide-react'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
import { restaurantQueryKeys, restaurantsApi, slotQueryKeys, slotsApi } from '@/services/api/client'
import { useCampusBiteWebSocket } from '@/services/websocket/client'
import { useAuthStore } from '@/store/useAuthStore'
import type { CampusBiteEvent } from '@/types/websocket'
function remainingTime(expiresAt: string, now: number): string {
  const remainingSeconds = Math.max(0, Math.floor((new Date(expiresAt).getTime() - now) / 1000))
  if (!remainingSeconds) return 'Closed'
  const minutes = Math.floor(remainingSeconds / 60)
  const seconds = remainingSeconds % 60
  return `${minutes}m ${seconds.toString().padStart(2, '0')}s`
}

export default function StudentSlotsPage() {
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const queryClient = useQueryClient()
  const [reminder, setReminder] = useState<{ accessToken: string; slotId: string } | null>(null)
  const [restaurantId, setRestaurantId] = useState<number | ''>('')
  const [duration, setDuration] = useState(45)
  const [status, setStatus] = useState<
    'OPEN' | 'LOCKED' | 'EXPIRED' | 'CANCELLED' | 'PROCESSING' | 'COMPLETED' | ''
  >('')
  const [now, setNow] = useState(0)

  useEffect(() => {
    const interval = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(interval)
  }, [])

  const handleSocketEvent = useCallback(
    (event: CampusBiteEvent) => {
      if (event.event_type.startsWith('slot.')) {
        void queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
      }
      if (event.event_type === 'slot.reminder' && accessToken) {
        setReminder({ accessToken, slotId: event.entity_id })
      }
    },
    [accessToken, queryClient],
  )
  const { status: socketStatus, subscribe } = useCampusBiteWebSocket(handleSocketEvent)

  useEffect(() => {
    if (socketStatus !== 'connected' || user?.role !== 'STUDENT' || user.campus_id === null) {
      return
    }
    subscribe({ action: 'subscribe', scope: 'campus', entity_id: user.campus_id })
    void queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
  }, [queryClient, socketStatus, subscribe, user?.campus_id, user?.role])

  const restaurantsQuery = useQuery({
    queryKey: restaurantQueryKeys.list(user?.id),
    queryFn: () => restaurantsApi.list(accessToken ?? ''),
    enabled: Boolean(
      accessToken && user?.role === 'STUDENT' && user.campus_id !== null,
    ),
  })
  const slotsQuery = useQuery({
    queryKey: [...slotQueryKeys.list(user?.id ?? null, user?.campus_id ?? null), status, restaurantId],
    queryFn: () =>
      slotsApi.list(
        accessToken ?? '',
        restaurantId === '' ? undefined : restaurantId,
        status || undefined,
      ),
    enabled: Boolean(
      accessToken && user?.role === 'STUDENT' && user.campus_id !== null,
    ),
    refetchInterval: 15_000,
  })

  const createMutation = useMutation({
    mutationFn: () =>
      slotsApi.create(accessToken ?? '', {
        restaurant_id: restaurantId === '' ? 0 : restaurantId,
        duration_minutes: duration,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
    },
  })

  const activeSlots = useMemo(
    () => slotsQuery.data?.filter((slot) => slot.status === 'OPEN') ?? [],
    [slotsQuery.data],
  )
  const closedSlots = useMemo(
    () => slotsQuery.data?.filter((slot) => slot.status !== 'OPEN') ?? [],
    [slotsQuery.data],
  )

  return (
    <div className="space-y-8">
      <section className="rounded-[2rem] bg-[#173b32] px-6 py-8 text-white">
        <p className="text-xs font-semibold tracking-wide text-[#ffe2bd]">CAMPUS GROUP ORDERS</p>
        <h1 className="mt-2 text-3xl font-bold">Find or create a campus slot</h1>
        <p className="mt-3 max-w-2xl text-sm text-white/75">
          Slots are scoped to your campus. Restaurants and menus remain available across CampusBite.
        </p>
      </section>

      {reminder?.accessToken === accessToken ? (
        <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950" role="status">
          A slot you joined closes soon.{' '}
          <Link className="font-bold underline" href={`/student/slots/${reminder.slotId}`}>
            View slot
          </Link>
        </p>
      ) : null}

      <section className="rounded-2xl border border-border bg-card p-5">
        <div className="flex items-center gap-2">
          <Plus aria-hidden="true" className="size-4 text-primary" />
          <h2 className="font-bold">Create a slot</h2>
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-[1fr_180px_auto]">
          <label className="text-sm">
            <span className="mb-2 block font-semibold">Restaurant</span>
            <select
              className="w-full rounded-lg border border-border bg-background px-3 py-2"
              onChange={(event) => setRestaurantId(event.target.value ? Number(event.target.value) : '')}
              value={restaurantId}
            >
              <option value="">Select a restaurant</option>
              {restaurantsQuery.data?.map((restaurant) => (
                <option key={restaurant.id} value={restaurant.id}>
                  {restaurant.name}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-2 block font-semibold">Duration</span>
            <input
              className="w-full rounded-lg border border-border bg-background px-3 py-2"
              max={60}
              min={30}
              onChange={(event) => setDuration(Number(event.target.value))}
              type="number"
              value={duration}
            />
          </label>
          <button
            className="self-end rounded-lg bg-primary px-4 py-2.5 text-sm font-bold text-primary-foreground disabled:opacity-50"
            disabled={restaurantId === '' || duration < 30 || duration > 60 || createMutation.isPending}
            onClick={() => createMutation.mutate()}
            type="button"
          >
            {createMutation.isPending ? 'Creating...' : 'Create slot'}
          </button>
        </div>
        {createMutation.isError ? (
          <p className="mt-3 text-sm text-red-700">The slot could not be created. Check the duration and restaurant.</p>
        ) : null}
      </section>

      <section className="space-y-5">
        <div className="flex flex-wrap items-center gap-3">
          <select
            aria-label="Filter slots by status"
            className="rounded-full border border-border bg-card px-4 py-2 text-sm"
            onChange={(event) =>
              setStatus(
                event.target.value as
                  | 'OPEN'
                  | 'LOCKED'
                  | 'EXPIRED'
                  | 'CANCELLED'
                  | 'PROCESSING'
                  | 'COMPLETED'
                  | '',
              )
            }
            value={status}
          >
            <option value="">All statuses</option>
            <option value="OPEN">Open</option>
            <option value="EXPIRED">Expired</option>
            <option value="CANCELLED">Cancelled</option>
          </select>
        </div>

        {slotsQuery.isLoading ? (
          <LoadingState label="Loading campus slots..." />
        ) : slotsQuery.isError ? (
          <ErrorState message="We couldn't load campus slots. Please try again." />
        ) : activeSlots.length === 0 && closedSlots.length === 0 ? (
          <EmptyState
            title="No slots available"
            description="Create the first slot for a restaurant on your campus."
          />
        ) : (
          <>
            {[{ title: 'Open slots', slots: activeSlots }, { title: 'Closed slots', slots: closedSlots }].map(
              (group) =>
                group.slots.length ? (
                  <div className="space-y-3" key={group.title}>
                    <h2 className="text-lg font-bold">{group.title}</h2>
                    <div className="grid gap-4 md:grid-cols-2">
                      {group.slots.map((slot) => (
                        <Link
                          className="rounded-2xl border border-border bg-card p-5 transition hover:border-primary/40"
                          href={`/student/slots/${slot.id}`}
                          key={slot.id}
                        >
                          <div className="flex items-start justify-between gap-3">
                            <div>
                              <h3 className="font-bold">{slot.restaurant_name}</h3>
                              <p className="mt-1 text-sm text-muted">{slot.cuisine_type}</p>
                            </div>
                            <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-primary">
                              {slot.status}
                            </span>
                          </div>
                          <div className="mt-5 flex flex-wrap gap-4 text-sm text-muted">
                            <span className="inline-flex items-center gap-1.5">
                              <Users aria-hidden="true" className="size-4" />
                              {slot.participant_count} participants
                            </span>
                            <span className="inline-flex items-center gap-1.5">
                              <Clock3 aria-hidden="true" className="size-4" />
                              {slot.status === 'OPEN' ? remainingTime(slot.expires_at, now) : 'Closed'}
                            </span>
                          </div>
                          {slot.is_joined ? (
                            <p className="mt-3 text-xs font-bold text-primary">You joined this slot</p>
                          ) : null}
                        </Link>
                      ))}
                    </div>
                  </div>
                ) : null,
            )}
          </>
        )}
      </section>
    </div>
  )
}

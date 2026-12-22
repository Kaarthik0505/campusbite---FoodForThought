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
  if (now === 0) return 'Calculating…'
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
  const joinMutation = useMutation({
    mutationFn: (slotId: number) => slotsApi.join(accessToken ?? '', slotId),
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
      <section className="space-y-2">
        <p className="text-xs font-bold uppercase tracking-[0.12em] text-swiggy-orange">
          Campus group orders
        </p>
        <h1 className="text-2xl font-extrabold tracking-tight text-swiggy-ink">
          Find or create a campus slot
        </h1>
        <p className="text-sm text-swiggy-muted">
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

      <section className="rounded-2xl border border-swiggy-border bg-white p-5 shadow-[0_2px_8px_rgba(2,6,12,0.06)]">
        <div className="flex items-center gap-2">
          <Plus aria-hidden="true" className="size-4 text-swiggy-orange" />
          <h2 className="font-extrabold text-swiggy-ink">Create a slot</h2>
        </div>
        <div className="mt-4 grid min-w-0 grid-cols-1 gap-3 overflow-x-hidden">
          <label className="min-w-0 text-sm">
            <span className="mb-2 block font-semibold text-swiggy-ink">Restaurant</span>
            <select
              className="w-full min-w-0 max-w-full rounded-lg border border-swiggy-border bg-white px-3 py-2 text-swiggy-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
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
          <label className="min-w-0 text-sm">
            <span className="mb-2 block font-semibold text-swiggy-ink">Duration</span>
            <input
              className="w-full min-w-0 max-w-full rounded-lg border border-swiggy-border bg-white px-3 py-2 text-swiggy-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
              max={60}
              min={30}
              onChange={(event) => setDuration(Number(event.target.value))}
              type="number"
              value={duration}
            />
          </label>
          <button
            className="w-full rounded-lg bg-swiggy-orange px-4 py-2.5 text-sm font-bold text-white transition hover:bg-swiggy-orange/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange disabled:cursor-not-allowed disabled:opacity-50"
            disabled={restaurantId === '' || duration < 30 || duration > 60 || createMutation.isPending}
            onClick={() => createMutation.mutate()}
            type="button"
          >
            {createMutation.isPending ? 'Creating...' : 'Create slot'}
          </button>
        </div>
        {createMutation.isError ? (
          <p className="mt-3 text-sm text-red-700" role="alert">The slot could not be created. Check the duration and restaurant.</p>
        ) : null}
      </section>

      <section className="space-y-5">
        <div className="flex flex-wrap items-center gap-3">
          <select
            aria-label="Filter slots by status"
            className="rounded-full border border-swiggy-border bg-white px-4 py-2 text-sm text-swiggy-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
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
            {joinMutation.isError ? (
              <p className="text-sm text-red-700" role="alert">
                We couldn&apos;t join that slot. Refresh the list and try again.
              </p>
            ) : null}
            {[{ title: 'Open slots', slots: activeSlots }, { title: 'Closed slots', slots: closedSlots }].map(
              (group) =>
                group.slots.length ? (
                  <div className="space-y-3" key={group.title}>
                    <h2 className="text-lg font-bold">{group.title}</h2>
                    <div className="grid gap-3">
                      {group.slots.map((slot) => (
                        <article
                          className="rounded-2xl border border-swiggy-border bg-white p-4 shadow-[0_2px_8px_rgba(2,6,12,0.06)]"
                          key={slot.id}
                        >
                          <div className="flex items-start justify-between gap-3">
                            <div className="min-w-0">
                              <h3 className="truncate font-extrabold text-swiggy-ink">{slot.restaurant_name}</h3>
                              <p className="mt-1 truncate text-sm text-swiggy-muted">{slot.cuisine_type}</p>
                            </div>
                            <span className={`shrink-0 rounded-full px-3 py-1 text-xs font-bold ${
                              slot.status === 'OPEN'
                                ? 'bg-swiggy-orange-soft text-swiggy-orange'
                                : 'bg-swiggy-canvas text-swiggy-muted'
                            }`}>
                              {slot.status}
                            </span>
                          </div>
                          <div className="mt-4 flex flex-wrap gap-x-4 gap-y-2 text-sm text-swiggy-muted">
                            <span className="inline-flex items-center gap-1.5">
                              <Users aria-hidden="true" className="size-4" />
                              {slot.participant_count} {slot.participant_count === 1 ? 'participant' : 'participants'}
                            </span>
                            <span className="inline-flex items-center gap-1.5">
                              <Clock3 aria-hidden="true" className="size-4" />
                              {slot.status === 'OPEN' ? remainingTime(slot.expires_at, now) : 'Closed'}
                            </span>
                            <span>{slot.duration_minutes} min duration</span>
                          </div>
                          {slot.is_joined ? (
                            <p className="mt-3 text-xs font-semibold text-swiggy-orange">You joined this slot</p>
                          ) : null}
                          {slot.status === 'OPEN' && slot.is_joined ? (
                            <Link
                              className="mt-4 flex min-h-11 w-full items-center justify-center rounded-xl bg-swiggy-orange px-4 py-2.5 text-sm font-extrabold text-white transition hover:bg-swiggy-orange/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
                              href={`/student/slots/${slot.id}/order`}
                            >
                              Order Now
                            </Link>
                          ) : slot.status === 'OPEN' ? (
                            <button
                              className="mt-4 min-h-11 w-full rounded-xl bg-swiggy-orange px-4 py-2.5 text-sm font-extrabold text-white transition hover:bg-swiggy-orange/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange disabled:cursor-not-allowed disabled:opacity-60"
                              disabled={joinMutation.isPending}
                              onClick={() => joinMutation.mutate(slot.id)}
                              type="button"
                            >
                              {joinMutation.isPending && joinMutation.variables === slot.id
                                ? 'Joining...'
                                : 'Join Slot'}
                            </button>
                          ) : (
                            <Link
                              className="mt-4 flex min-h-11 w-full items-center justify-center rounded-xl border border-swiggy-border px-4 py-2.5 text-sm font-bold text-swiggy-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
                              href={`/student/slots/${slot.id}`}
                            >
                              View Slot
                            </Link>
                          )}
                        </article>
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

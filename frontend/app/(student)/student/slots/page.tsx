'use client'

import { useCallback, useEffect, useMemo, useState } from 'react'
import Image from 'next/image'
import { useRouter } from 'next/navigation'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Clock3, Plus, Store } from 'lucide-react'
import { CampusBiteHeader } from '@/components/student/CampusBiteHeader'
import { CampusSlotListCard } from '@/components/student/CampusSlotListCard'
import {
  CampusSlotStatusFilter,
  filterSlotsByStatus,
  type SlotStatusFilter,
} from '@/components/student/CampusSlotStatusFilter'
import { restaurantQueryKeys, restaurantsApi, slotQueryKeys, slotsApi } from '@/services/api/client'
import { useCampusBiteWebSocket } from '@/services/websocket/client'
import { useAuthStore } from '@/store/useAuthStore'
import { getCampusOutletHref } from '@/components/student/campusOutletNavigation'
import type { RestaurantRead } from '@/types/api'
import type { CampusBiteEvent } from '@/types/websocket'

type RestaurantWithCampusMedia = RestaurantRead & {
  isVegetarian?: boolean
  is_vegetarian?: boolean
}

function outletIsVegetarian(restaurant: RestaurantRead): boolean {
  const outlet = restaurant as RestaurantWithCampusMedia
  return outlet.isVegetarian === true || outlet.is_vegetarian === true
}

function matchesSearch(search: string, values: Array<string | number | null | undefined>): boolean {
  const query = search.trim().toLocaleLowerCase()
  return query.length === 0 || values.some((value) => String(value ?? '').toLocaleLowerCase().includes(query))
}

export default function StudentSlotsPage() {
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const queryClient = useQueryClient()
  const router = useRouter()
  const userId = user?.id ?? null
  const campusId = user?.campus_id ?? null
  const [search, setSearch] = useState('')
  const [vegetarianOnly, setVegetarianOnly] = useState(false)
  const [statusFilter, setStatusFilter] = useState<SlotStatusFilter>('ALL')
  const [restaurantId, setRestaurantId] = useState<number | ''>('')
  const [durationInput, setDurationInput] = useState('45')
  const [now, setNow] = useState<number | null>(null)

  useEffect(() => {
    const intervalId = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(intervalId)
  }, [])

  const handleSocketEvent = useCallback(
    (event: CampusBiteEvent) => {
      if (event.event_type.startsWith('slot.')) {
        void queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
      }
    },
    [queryClient],
  )
  const { status: socketStatus, subscribe } = useCampusBiteWebSocket(handleSocketEvent)

  useEffect(() => {
    if (socketStatus !== 'connected' || user?.role !== 'STUDENT' || campusId === null) return
    subscribe({ action: 'subscribe', scope: 'campus', entity_id: campusId })
    void queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
  }, [campusId, queryClient, socketStatus, subscribe, user?.role])

  const restaurantsQuery = useQuery({
    queryKey: restaurantQueryKeys.list(userId),
    queryFn: () => restaurantsApi.list(accessToken ?? ''),
    enabled: Boolean(accessToken && user?.role === 'STUDENT' && campusId !== null),
  })
  const slotsQuery = useQuery({
    queryKey: slotQueryKeys.list(userId, campusId),
    queryFn: () => slotsApi.list(accessToken ?? ''),
    enabled: Boolean(accessToken && user?.role === 'STUDENT' && campusId !== null),
    refetchInterval: 15_000,
  })

  const createMutation = useMutation({
    mutationFn: () => {
      if (!accessToken || restaurantId === '' || !Number.isInteger(duration)) {
        throw new Error('Choose a campus outlet and a valid slot duration.')
      }
      return slotsApi.create(accessToken, {
        restaurant_id: restaurantId,
        duration_minutes: duration,
      })
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
    },
  })
  const joinMutation = useMutation({
    mutationFn: (slotId: number) => slotsApi.join(accessToken ?? '', slotId),
    onSuccess: async (slot) => {
      await queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
      router.push(getCampusOutletHref(slot.id, slot.restaurant_id))
    },
  })

  const campusRestaurants = useMemo(
    () => (restaurantsQuery.data ?? []).filter((restaurant) => restaurant.campus_id === campusId),
    [campusId, restaurantsQuery.data],
  )
  const visibleRestaurants = useMemo(
    () =>
      campusRestaurants.filter((restaurant) => {
        const searchMatches = matchesSearch(search, [
          restaurant.name,
          restaurant.cuisine_type,
          restaurant.pickup_point_name,
          restaurant.campus_name,
        ])
        return (
          restaurant.is_active &&
          searchMatches &&
          (!vegetarianOnly || outletIsVegetarian(restaurant))
        )
      }),
    [campusRestaurants, search, vegetarianOnly],
  )
  const restaurantsById = useMemo(
    () => new Map(campusRestaurants.map((restaurant) => [restaurant.id, restaurant])),
    [campusRestaurants],
  )
  const visibleSlots = useMemo(
    () =>
      (slotsQuery.data ?? []).filter((slot) => {
        const outlet = restaurantsById.get(slot.restaurant_id)
        return (
          slot.campus_id === campusId &&
          matchesSearch(search, [
            slot.id,
            slot.restaurant_name,
            slot.cuisine_type || outlet?.cuisine_type,
            outlet?.pickup_point_name,
            outlet?.campus_name,
          ]) &&
          (!vegetarianOnly || (outlet !== undefined && outletIsVegetarian(outlet)))
        )
      }),
    [campusId, restaurantsById, search, slotsQuery.data, vegetarianOnly],
  )
  const cancelledAvailable = (slotsQuery.data ?? []).some(
    (slot) => slot.campus_id === campusId && slot.status === 'CANCELLED',
  )
  const activeStatusFilter =
    statusFilter === 'CANCELLED' && !cancelledAvailable ? 'ALL' : statusFilter
  const statusFilteredSlots = useMemo(
    () => filterSlotsByStatus(visibleSlots, activeStatusFilter),
    [activeStatusFilter, visibleSlots],
  )
  const openSlots = useMemo(
    () => statusFilteredSlots.filter((slot) => slot.status === 'OPEN'),
    [statusFilteredSlots],
  )
  const closedSlots = useMemo(
    () => statusFilteredSlots.filter((slot) => slot.status !== 'OPEN'),
    [statusFilteredSlots],
  )
  const duration = Number(durationInput)
  const validDuration =
    durationInput.trim().length > 0 &&
    Number.isInteger(duration) &&
    duration >= 30 &&
    duration <= 60
  const selectedOutlet = visibleRestaurants.some((restaurant) => restaurant.id === restaurantId)
  const showOpenSlots = activeStatusFilter === 'ALL' || activeStatusFilter === 'OPEN'
  const showClosedSlots = activeStatusFilter !== 'OPEN'
  const closedHeading =
    activeStatusFilter === 'EXPIRED'
      ? 'Expired slots'
      : activeStatusFilter === 'CANCELLED'
        ? 'Cancelled slots'
        : 'Closed slots'

  return (
    <div className="relative isolate -mx-4 min-h-dvh overflow-x-clip bg-white text-[#110500]">
      <Image
        alt=""
        aria-hidden="true"
        className="pointer-events-none absolute left-0 top-0 z-0 h-auto w-full select-none"
        draggable={false}
        height={1664}
        priority
        sizes="(max-width: 430px) 100vw, 430px"
        src="/images/campusbite-bg.png"
        unoptimized
        width={768}
      />
      <CampusBiteHeader
        onSearchChange={setSearch}
        onToggleVegetarian={() => setVegetarianOnly((current) => !current)}
        search={search}
        vegetarianOnly={vegetarianOnly}
      />

      <div
        className="relative z-10 space-y-3 px-4 pb-[150px] pt-8"
        style={{
          backgroundImage:
            'linear-gradient(to bottom, transparent 0, transparent 20px, #fff 80px)',
        }}
      >
        <span className="sr-only" role="status">
          {socketStatus === 'connected'
            ? 'Live slot updates connected'
            : 'Slot updates refreshing'}
        </span>

        <section
          aria-labelledby="create-campus-slot-heading"
          className="relative isolate overflow-hidden rounded-[24px] border border-[#FFC8B0] bg-gradient-to-br from-[#FFF7F2] via-[#FFFDFC] to-[#F5F0FF] shadow-[0_6px_20px_rgba(255,85,0,0.12)]"
        >
          <div className="grid min-w-0 grid-cols-[96px_minmax(0,1fr)] items-center gap-3 p-3">
            <div className="relative mx-auto size-24 shrink-0">
              <Image
                alt=""
                aria-hidden="true"
                className="object-contain"
                fill
                sizes="76px"
                src="/images/slot-logo.png"
                unoptimized
              />
            </div>
            <div className="min-w-0">
              <h1
                className="text-[22px] font-extrabold leading-tight tracking-tight text-[#110500]"
                id="create-campus-slot-heading"
              >
                Create New Slot
              </h1>
              <p className="mt-0.5 text-xs leading-4 text-[#6B5149]">
                Start a group order batch to unlock free campus delivery
              </p>
              <label className="mt-2 block text-xs font-medium text-[#24160F]">
                <span className="mb-1 block">Select Campus Outlet</span>
                <span className="relative block">
                  <Store
                    aria-hidden="true"
                    className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-[#815D55]"
                  />
                  <select
                    aria-label="Select campus outlet"
                    className="h-9 w-full appearance-none rounded-lg border border-[#E8CFC7] bg-white/80 pl-9 pr-8 text-sm text-[#382820] shadow-sm outline-none focus-visible:ring-2 focus-visible:ring-[#FF5200] disabled:opacity-60"
                    disabled={restaurantsQuery.isLoading || visibleRestaurants.length === 0}
                    onChange={(event) =>
                      setRestaurantId(event.target.value ? Number(event.target.value) : '')
                    }
                    value={selectedOutlet ? restaurantId : ''}
                  >
                    <option value="">
                      {restaurantsQuery.isLoading
                        ? 'Loading campus outlets…'
                        : visibleRestaurants.length
                          ? 'Choose an outlet'
                          : 'No outlets match these filters'}
                    </option>
                    {visibleRestaurants.map((restaurant) => (
                      <option key={restaurant.id} value={restaurant.id}>
                        {restaurant.name}
                      </option>
                    ))}
                  </select>
                </span>
              </label>

              <label className="mt-2 block text-xs font-medium text-[#24160F]">
                <span className="mb-1 block">Duration (mins)</span>
                <span className="flex h-9 items-center overflow-hidden rounded-lg border border-[#FF6A00] bg-white/85 focus-within:ring-2 focus-within:ring-[#FF5200]">
                  <input
                    aria-label="Duration in minutes"
                    className="h-full min-w-0 flex-1 bg-transparent px-3 text-sm text-[#110500] outline-none"
                    max={60}
                    min={30}
                    onChange={(event) => setDurationInput(event.target.value)}
                    step={1}
                    type="number"
                    value={durationInput}
                  />
                  <span className="px-3 text-sm text-[#6B5149]">mins</span>
                </span>
              </label>
            </div>
          </div>

          <div className="flex min-w-0 flex-wrap items-center justify-between gap-2 border-t border-[#F4D6CA] px-3 py-2">
            <p className="flex min-w-0 flex-1 items-center gap-1.5 text-[11px] leading-4 text-[#6B5149]">
              <Clock3 aria-hidden="true" className="size-4 shrink-0 text-[#FF6A00]" />
              <span className="min-w-0">
                {validDuration
                  ? `Open for ${duration}m · Auto-closes`
                  : 'Choose 30–60 mins'}
              </span>
            </p>
            <button
              className="inline-flex min-h-9 shrink-0 items-center gap-1 whitespace-nowrap rounded-full bg-gradient-to-r from-[#6B1FB8] to-[#4F12A8] px-3 text-xs font-bold text-white shadow-[0_4px_12px_rgba(79,18,168,0.24)] transition hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#6B1FB8] disabled:cursor-not-allowed disabled:opacity-50"
              disabled={
                !selectedOutlet ||
                !validDuration ||
                createMutation.isPending ||
                restaurantsQuery.isError
              }
              onClick={() => createMutation.mutate()}
              type="button"
            >
              <Plus aria-hidden="true" className="size-4" />
              {createMutation.isPending ? 'Creating…' : 'Create Slot'}
              <span aria-hidden="true">→</span>
            </button>
          </div>
        </section>

        {restaurantsQuery.isError ? (
          <div className="flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800" role="alert">
            <span>Campus outlets could not be loaded.</span>
            <button
              className="min-h-8 shrink-0 rounded-lg border border-red-300 bg-white px-3 font-bold"
              onClick={() => void restaurantsQuery.refetch()}
              type="button"
            >
              Retry
            </button>
          </div>
        ) : null}
        {createMutation.isError ? (
          <p className="text-xs font-medium text-red-700" role="alert">
            The slot could not be created. Check the selected outlet and duration, then try again.
          </p>
        ) : null}

        <CampusSlotStatusFilter
          cancelledAvailable={cancelledAvailable}
          onChange={setStatusFilter}
          value={activeStatusFilter}
        />

        {joinMutation.isError ? (
          <p className="text-xs font-medium text-red-700" role="alert">
            We couldn&apos;t join that slot. Refresh the list and try again.
          </p>
        ) : null}
        {slotsQuery.isError ? (
          <div className="flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800" role="alert">
            <span>Campus slots could not be loaded.</span>
            <button
              className="min-h-8 shrink-0 rounded-lg border border-red-300 bg-white px-3 font-bold"
              onClick={() => void slotsQuery.refetch()}
              type="button"
            >
              Retry
            </button>
          </div>
        ) : null}

        {showOpenSlots ? <section aria-labelledby="open-campus-slots-heading" className="space-y-3">
          <h2 className="text-lg font-extrabold text-[#110500]" id="open-campus-slots-heading">
            Open slots
          </h2>
          {slotsQuery.isLoading ? (
            <div aria-label="Loading open slots" className="space-y-3" role="status">
              <SlotCardSkeleton />
              <SlotCardSkeleton />
            </div>
          ) : slotsQuery.isError ? null : openSlots.length ? (
            <div className="space-y-3">
              {openSlots.map((slot) => (
                <CampusSlotListCard
                  key={slot.id}
                  isJoining={joinMutation.isPending && joinMutation.variables === slot.id}
                  now={now}
                  onJoin={() => joinMutation.mutate(slot.id)}
                  outlet={restaurantsById.get(slot.restaurant_id)}
                  slot={slot}
                />
              ))}
            </div>
          ) : (
            <p className="rounded-2xl border border-dashed border-[#E8DAD5] bg-white/90 p-4 text-sm text-[#6B5149]">
              No open slots match these filters.
            </p>
          )}
        </section> : null}

        {showClosedSlots ? <section aria-labelledby="closed-campus-slots-heading" className="space-y-3">
          <h2 className="text-lg font-extrabold text-[#110500]" id="closed-campus-slots-heading">
            {closedHeading}
          </h2>
          {slotsQuery.isLoading ? (
            <div aria-label="Loading closed slots" className="space-y-3" role="status">
              <SlotCardSkeleton closed />
            </div>
          ) : slotsQuery.isError ? null : closedSlots.length ? (
            <div className="space-y-3">
              {closedSlots.map((slot) => (
                <CampusSlotListCard
                  closed
                  key={slot.id}
                  now={now}
                  outlet={restaurantsById.get(slot.restaurant_id)}
                  slot={slot}
                />
              ))}
            </div>
          ) : (
            <p className="rounded-2xl border border-dashed border-[#E8DAD5] bg-white/90 p-4 text-sm text-[#6B5149]">
              No closed slots match these filters.
            </p>
          )}
        </section> : null}
      </div>
    </div>
  )
}

function SlotCardSkeleton({ closed = false }: Readonly<{ closed?: boolean }>) {
  return (
    <div
      aria-hidden="true"
      className={`flex min-h-[132px] animate-pulse items-center gap-3 rounded-[22px] border p-3 ${
        closed
          ? 'border-[#E0DDE8] bg-gradient-to-br from-[#FAFAFC] to-[#F0EFF6]'
          : 'border-[#FFC7B1] bg-gradient-to-br from-[#FFF7F2] to-[#F5F0FF]'
      }`}
    >
      <span className="size-[84px] shrink-0 rounded-2xl bg-[#E9E1E9]" />
      <span className="min-w-0 flex-1 space-y-2">
        <span className="block h-4 w-2/3 rounded bg-[#E9E1E9]" />
        <span className="block h-3 w-full rounded bg-[#E9E1E9]" />
        <span className="block h-3 w-1/2 rounded bg-[#E9E1E9]" />
      </span>

    </div>
  )
}

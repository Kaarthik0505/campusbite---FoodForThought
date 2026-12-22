'use client'

import { useCallback, useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import Image from 'next/image'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowRight,
  ChevronRight,
  Star,
} from 'lucide-react'
import { ErrorState } from '@/components/common/ErrorState'
import { CampusBiteHeader } from '@/components/student/CampusBiteHeader'
import { CampusSlotsSection } from '@/components/student/CampusSlotsSection'
import { CAMPUSBITE_SHOWCASE_RESTAURANTS } from '@/components/student/showcaseDemoData'
import {
  orderQueryKeys,
  ordersApi,
  restaurantQueryKeys,
  restaurantsApi,
  slotQueryKeys,
  slotsApi,
} from '@/services/api/client'
import { useCampusBiteWebSocket } from '@/services/websocket/client'
import { useAuthStore } from '@/store/useAuthStore'
import {
  studentOrderTrackingEventTypes,
  type CampusBiteEvent,
} from '@/types/websocket'

const categories = ['All', 'Pizza', 'Rice Bowls', 'Beverages', 'Snacks']

export default function CampusBitePage() {
  const [search, setSearch] = useState('')
  const [vegetarianOnly, setVegetarianOnly] = useState(false)
  const [category, setCategory] = useState('All')
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const userId = user?.id ?? null
  const campusId = user?.campus_id ?? null
  const queryClient = useQueryClient()

  const restaurantsQuery = useQuery({
    queryKey: restaurantQueryKeys.list(userId),
    queryFn: () => restaurantsApi.list(accessToken ?? ''),
    enabled: Boolean(accessToken && user?.role === 'STUDENT'),
  })
  const slotsQuery = useQuery({
    queryKey: slotQueryKeys.list(userId, campusId),
    queryFn: () => {
      if (!accessToken) throw new Error('Sign in to browse campus slots.')
      return slotsApi.list(accessToken, undefined, 'OPEN')
    },
    enabled: Boolean(accessToken && user?.role === 'STUDENT' && campusId !== null),
    refetchInterval: 15_000,
  })
  const ordersQuery = useQuery({
    queryKey: orderQueryKeys.list(userId),
    queryFn: () => ordersApi.list(accessToken ?? '', { limit: 5 }),
    enabled: Boolean(accessToken && user?.role === 'STUDENT'),
  })

  const handleSocketEvent = useCallback(
    (event: CampusBiteEvent) => {
      if (event.event_type.startsWith('slot.')) {
        void queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
      }
      if (studentOrderTrackingEventTypes.has(event.event_type)) {
        void queryClient.invalidateQueries({ queryKey: orderQueryKeys.all })
      }
    },
    [queryClient],
  )
  const { status: socketStatus, subscribe } =
    useCampusBiteWebSocket(handleSocketEvent)

  useEffect(() => {
    if (socketStatus !== 'connected' || user?.role !== 'STUDENT') return
    if (campusId !== null) {
      subscribe({ action: 'subscribe', scope: 'campus', entity_id: campusId })
    }
    for (const order of ordersQuery.data ?? []) {
      subscribe({ action: 'subscribe', scope: 'order', entity_id: order.id })
      if (order.batch_id !== null) {
        subscribe({ action: 'subscribe', scope: 'batch', entity_id: order.batch_id })
      }
    }
  }, [campusId, ordersQuery.data, socketStatus, subscribe, user?.role])

  const campusRestaurants = useMemo(
    () =>
      (restaurantsQuery.data ?? []).filter(
        (restaurant) => restaurant.campus_id === campusId,
      ),
    [campusId, restaurantsQuery.data],
  )
  const campusSlots = useMemo(
    () =>
      (slotsQuery.data ?? []).filter(
        (slot) => slot.campus_id === campusId && slot.status === 'OPEN',
      ),
    [campusId, slotsQuery.data],
  )
  const normalizedSearch = search.trim().toLocaleLowerCase()
  const visibleSlots = campusSlots.filter((slot) =>
    `${slot.restaurant_name} ${slot.cuisine_type} ${slot.id}`
      .toLocaleLowerCase()
      .includes(normalizedSearch),
  )
  const visibleShowcaseRestaurants = CAMPUSBITE_SHOWCASE_RESTAURANTS.filter(
    (restaurant) => {
      const matchesSearch =
        normalizedSearch.length === 0 ||
        `${restaurant.name} ${restaurant.cuisine} ${restaurant.category}`
          .toLocaleLowerCase()
          .includes(normalizedSearch)
      const matchesCategory =
        category === 'All' || restaurant.category === category
      return (
        matchesSearch &&
        matchesCategory &&
        (!vegetarianOnly || restaurant.isVegetarian)
      )
    },
  )
  const pickupPoint =
    campusRestaurants[0]?.pickup_point_name || 'Main Canteen & Pickup Point'

  return (
    <div className="-mx-4 min-h-dvh overflow-x-clip bg-white text-[#0A0B0E]">
      <CampusBiteHeader
        onSearchChange={setSearch}
        onToggleVegetarian={() => setVegetarianOnly((current) => !current)}
        search={search}
        vegetarianOnly={vegetarianOnly}
      />

      <main className="space-y-5 px-4 pb-8 pt-5">
        <span className="sr-only" role="status">
          {socketStatus === 'connected'
            ? 'Live slot updates connected'
            : 'Slot updates refreshing'}
        </span>
        <CampusSlotsSection
          hasError={slotsQuery.isError}
          isLoading={slotsQuery.isLoading}
          onRetry={() => void slotsQuery.refetch()}
          slots={visibleSlots}
        />

        <div
          aria-label="Restaurant categories"
          className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 scrollbar-none"
          role="group"
        >
          {categories.map((item) => {
            const selected = category === item
            return (
              <button
                aria-pressed={selected}
                className={`inline-flex min-h-11 shrink-0 items-center rounded-full px-4 text-sm font-semibold transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#6B1FB8] ${
                  selected
                    ? 'bg-[#6B1FB8] text-white shadow-[0_4px_12px_rgba(107,31,184,0.18)]'
                    : 'bg-[#F3F0FF] text-[#27243A] hover:bg-[#E9E1F7]'
                }`}
                key={item}
                onClick={() => setCategory(item)}
                type="button"
              >
                {item}
              </button>
            )
          })}
        </div>

        <section
          aria-labelledby="campusbite-restaurants-heading"
          className="space-y-3"
          id="restaurants"
        >
          <div className="flex items-center justify-between gap-3">
            <h2
              className="text-[22px] font-extrabold tracking-tight text-[#0A0B0E]"
              id="campusbite-restaurants-heading"
            >
              Top Restaurants
            </h2>
            <Link
              className="inline-flex shrink-0 items-center gap-1 text-sm font-semibold text-[#6B1FB8] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#6B1FB8]"
              href="/student/slots"
            >
              See All <ChevronRight aria-hidden="true" className="size-4" />
            </Link>
          </div>

          {visibleShowcaseRestaurants.length ? (
            <div className="-mx-4 flex snap-x gap-3 overflow-x-auto px-4 pb-2 scrollbar-none">
              {visibleShowcaseRestaurants.map((restaurant) => (
                <article
                  className="w-[148px] shrink-0 snap-start overflow-hidden rounded-[20px] border border-[#E5E7EB] bg-white shadow-[0_4px_14px_rgba(10,11,14,0.10)]"
                  key={restaurant.id}
                >
                  <div className="relative h-[112px] overflow-hidden bg-[#F3F0FF]">
                    <Image
                      alt=""
                      className="object-cover"
                      fill
                      sizes="148px"
                      src={restaurant.image}
                    />
                    <span className="absolute right-2 top-2 inline-flex items-center gap-1 rounded-full bg-white/95 px-2 py-1 text-[10px] font-semibold text-[#15803D] shadow-sm">
                      <span aria-hidden="true" className="size-2 rounded-full bg-[#16A34A]" />
                      Open
                    </span>
                  </div>
                  <div className="p-2.5">
                    <h3 className="truncate text-sm font-bold text-[#111827]">
                      {restaurant.name}
                    </h3>
                    <div className="mt-1.5 flex items-center justify-between gap-2">
                      <span className="inline-flex min-w-0 items-center gap-1 truncate text-[11px] text-[#5A6072]">
                        <Star
                          aria-hidden="true"
                          className="size-3 shrink-0 fill-[#FF6A00] text-[#FF6A00]"
                        />
                        {restaurant.rating.toFixed(1)}
                        <span aria-hidden="true">·</span>
                        {restaurant.distanceKm.toFixed(1)} km
                      </span>
                      <Link
                        aria-label={`Browse live slots for ${restaurant.name}`}
                        className="grid size-8 shrink-0 place-items-center rounded-full bg-[#F3F0FF] text-[#6B1FB8] transition hover:bg-[#E9E1F7] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#6B1FB8]"
                        href="/student/slots"
                      >
                        <ArrowRight aria-hidden="true" className="size-4" />
                      </Link>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <p className="rounded-2xl border border-[#E5E7EB] bg-white p-4 text-sm text-[#5A6072]">
              No restaurants match these filters.
            </p>
          )}
        </section>

        <details className="rounded-2xl border border-[#E5E7EB] bg-white px-4 py-3 text-xs text-[#5A6072]">
          <summary className="cursor-pointer font-semibold text-[#111827]">
            Live campus outlets ({campusRestaurants.length}) · Pickup {pickupPoint}
          </summary>
          {restaurantsQuery.isError ? (
            <div className="mt-3">
              <ErrorState message="Campus outlets could not be loaded." />
            </div>
          ) : (
            <div className="mt-2 divide-y divide-[#E5E7EB]">
              {campusRestaurants.map((restaurant) => (
                <Link
                  aria-label={`View ${restaurant.name} menu`}
                  className="flex min-h-12 items-center justify-between gap-3 py-2 text-[#111827] focus-visible:outline-2 focus-visible:outline-[#6B1FB8]"
                  href={`/student/restaurants/${restaurant.id}`}
                  key={restaurant.id}
                >
                  <span className="min-w-0 truncate">
                    {restaurant.name} · {restaurant.cuisine_type}
                  </span>
                  <ChevronRight
                    aria-hidden="true"
                    className="size-4 shrink-0 text-[#6B1FB8]"
                  />
                </Link>
              ))}
            </div>
          )}
          {ordersQuery.isError ? (
            <div className="mt-3">
              <ErrorState message="We couldn't load your recent orders. Open My Orders to retry." />
            </div>
          ) : null}
          <p className="mt-3 border-t border-[#E5E7EB] pt-3 leading-5">
            Venue cards, ratings and distances above are illustrative. Slots, outlet menus,
            orders and payments use the live CampusBite API; restaurant, payment and delivery
            operations are simulated with no third-party integrations or promotional discounts.
          </p>
        </details>
      </main>
    </div>
  )
}

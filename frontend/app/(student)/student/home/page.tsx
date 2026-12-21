'use client'

import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { CuisineRail } from '@/components/student/CuisineRail'
import { HomeFilterBar } from '@/components/student/HomeFilterBar'
import { RestaurantCard } from '@/components/student/RestaurantCard'
import { SearchRow } from '@/components/student/SearchRow'
import {
  restaurantQueryKeys,
  restaurantsApi,
  slotQueryKeys,
  slotsApi,
} from '@/services/api/client'
import { useAuthStore } from '@/store/useAuthStore'

function RestaurantCardSkeleton() {
  return (
    <div
      aria-hidden="true"
      className="flex animate-pulse gap-3 rounded-2xl border border-swiggy-border bg-white p-3"
    >
      <div className="h-[132px] w-[118px] shrink-0 rounded-2xl bg-swiggy-canvas" />
      <div className="flex min-w-0 flex-1 flex-col gap-3 py-1">
        <div className="h-4 w-3/4 rounded bg-swiggy-canvas" />
        <div className="h-3 w-1/2 rounded bg-swiggy-green-soft" />
        <div className="h-5 w-2/5 rounded-full bg-swiggy-canvas" />
        <div className="mt-auto h-3 w-2/3 rounded bg-swiggy-canvas" />
      </div>
    </div>
  )
}

function RestaurantFeedSkeleton() {
  return (
    <div aria-label="Loading restaurants" className="space-y-3" role="status">
      <span className="sr-only">Finding restaurants around your campus…</span>
      {Array.from({ length: 3 }, (_, index) => (
        <RestaurantCardSkeleton key={index} />
      ))}
    </div>
  )
}

export default function StudentHomePage() {
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const [search, setSearch] = useState('')
  const [selectedCuisine, setSelectedCuisine] = useState('All')
  const [openSlotsOnly, setOpenSlotsOnly] = useState(false)
  const [lowFeeFirst, setLowFeeFirst] = useState(false)

  const restaurantsQuery = useQuery({
    queryKey: restaurantQueryKeys.list(user?.id),
    queryFn: () => {
      if (!accessToken) throw new Error('Sign in to browse restaurants.')
      return restaurantsApi.list(accessToken)
    },
    enabled: Boolean(accessToken && user?.role === 'STUDENT'),
  })
  const slotsQuery = useQuery({
    queryKey: [
      ...slotQueryKeys.list(user?.id ?? null, user?.campus_id ?? null),
      'status',
      'OPEN',
    ],
    queryFn: () => {
      if (!accessToken) throw new Error('Sign in to view open slots.')
      return slotsApi.list(accessToken, undefined, 'OPEN')
    },
    enabled: Boolean(accessToken && user?.role === 'STUDENT'),
  })

  const restaurants = useMemo(() => restaurantsQuery.data ?? [], [restaurantsQuery.data])
  const cuisines = useMemo(
    () => [...new Set(restaurants.map((restaurant) => restaurant.cuisine_type))],
    [restaurants],
  )
  const openRestaurantIds = useMemo(
    () => new Set((slotsQuery.data ?? []).map((slot) => slot.restaurant_id)),
    [slotsQuery.data],
  )
  const visibleRestaurants = useMemo(() => {
    const normalizedSearch = search.trim().toLocaleLowerCase()
    const matches = restaurants.filter((restaurant) => {
      const matchesCuisine =
        selectedCuisine === 'All' || restaurant.cuisine_type === selectedCuisine
      const matchesSearch =
        normalizedSearch.length === 0 ||
        `${restaurant.name} ${restaurant.cuisine_type}`
          .toLocaleLowerCase()
          .includes(normalizedSearch)
      const matchesOpenSlot = !openSlotsOnly || openRestaurantIds.has(restaurant.id)
      return matchesCuisine && matchesSearch && matchesOpenSlot
    })

    if (!lowFeeFirst) return matches

    return [...matches].sort((left, right) => {
      const leftFee = Number(left.base_delivery_fee)
      const rightFee = Number(right.base_delivery_fee)
      return (
        (Number.isFinite(leftFee) ? leftFee : Number.POSITIVE_INFINITY) -
        (Number.isFinite(rightFee) ? rightFee : Number.POSITIVE_INFINITY)
      )
    })
  }, [
    lowFeeFirst,
    openRestaurantIds,
    openSlotsOnly,
    restaurants,
    search,
    selectedCuisine,
  ])

  const selectCuisine = (cuisine: string) => {
    setSelectedCuisine((current) =>
      cuisine === 'All' || current === cuisine ? 'All' : cuisine,
    )
  }
  const selectAll = () => {
    setSelectedCuisine('All')
    setOpenSlotsOnly(false)
    setLowFeeFirst(false)
  }

  const openSlotsError = openSlotsOnly && slotsQuery.isError
  const restaurantError = restaurantsQuery.isError
  const isLoading =
    restaurantsQuery.isLoading || (openSlotsOnly && slotsQuery.isPending)

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <p className="text-xs font-bold uppercase tracking-[0.12em] text-swiggy-orange">
          Made for your break
        </p>
        <h1 className="text-2xl font-extrabold tracking-tight text-swiggy-ink">
          Restaurants around you
        </h1>
      </header>

      <SearchRow onChange={setSearch} value={search} />

      <CuisineRail
        cuisines={cuisines}
        onSelectCuisine={selectCuisine}
        selectedCuisine={selectedCuisine}
      />

      <HomeFilterBar
        cuisines={cuisines}
        lowFeeFirst={lowFeeFirst}
        onSelectAll={selectAll}
        onSelectCuisine={selectCuisine}
        onToggleLowFee={() => setLowFeeFirst((selected) => !selected)}
        onToggleOpenSlots={() => setOpenSlotsOnly((selected) => !selected)}
        openSlotsOnly={openSlotsOnly}
        selectedCuisine={selectedCuisine}
      />

      <section aria-label="Restaurants" className="space-y-3" id="restaurants">
        {isLoading ? (
          <RestaurantFeedSkeleton />
        ) : restaurantError || openSlotsError ? (
          <div className="space-y-4">
            <ErrorState
              message={
                restaurantError
                  ? "We couldn't load restaurants. Check your connection and try again."
                  : "We couldn't load open slots. Check your connection and try again."
              }
            />
            <button
              className="rounded-full border border-swiggy-border bg-white px-4 py-2 text-sm font-semibold text-swiggy-ink hover:bg-swiggy-canvas"
              onClick={() => {
                if (restaurantError) void restaurantsQuery.refetch()
                else void slotsQuery.refetch()
              }}
              type="button"
            >
              Try again
            </button>
          </div>
        ) : restaurants.length === 0 ? (
          <EmptyState
            title="No restaurants here just yet"
            description="There are no active participating restaurants right now. Check back soon."
          />
        ) : visibleRestaurants.length > 0 ? (
          <div className="space-y-3">
            {visibleRestaurants.map((restaurant) => (
              <RestaurantCard
                hasOpenSlot={openRestaurantIds.has(restaurant.id)}
                key={restaurant.id}
                restaurant={restaurant}
              />
            ))}
          </div>
        ) : (
          <EmptyState
            title={openSlotsOnly ? 'No restaurants with open slots' : 'No matching restaurants'}
            description={
              openSlotsOnly
                ? 'Try another filter or check back when more campus slots open.'
                : 'Try another search or choose a different cuisine.'
            }
          />
        )}
      </section>
    </div>
  )
}

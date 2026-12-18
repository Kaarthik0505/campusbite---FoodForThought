'use client'

import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowRight, MapPin, Search, Sparkles } from 'lucide-react'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
import { RestaurantCard } from '@/components/student/RestaurantCard'
import { restaurantQueryKeys, restaurantsApi } from '@/services/api/client'
import { useAuthStore } from '@/store/useAuthStore'

export default function StudentHomePage() {
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const [search, setSearch] = useState('')
  const [selectedCuisine, setSelectedCuisine] = useState('All')
  const restaurantsQuery = useQuery({
    queryKey: restaurantQueryKeys.list(user?.id),
    queryFn: () => {
      if (!accessToken) throw new Error('Sign in to browse restaurants.')
      return restaurantsApi.list(accessToken)
    },
    enabled: Boolean(accessToken && user?.role === 'STUDENT'),
  })

  const restaurants = useMemo(() => restaurantsQuery.data ?? [], [restaurantsQuery.data])
  const cuisines = useMemo(
    () => ['All', ...new Set(restaurants.map((restaurant) => restaurant.cuisine_type))],
    [restaurants],
  )
  const visibleRestaurants = useMemo(() => {
    const normalizedSearch = search.trim().toLocaleLowerCase()
    return restaurants.filter((restaurant) => {
      const matchesCuisine =
        selectedCuisine === 'All' || restaurant.cuisine_type === selectedCuisine
      const matchesSearch =
        normalizedSearch.length === 0 ||
        `${restaurant.name} ${restaurant.cuisine_type} ${restaurant.description}`
          .toLocaleLowerCase()
          .includes(normalizedSearch)
      return matchesCuisine && matchesSearch
    })
  }, [restaurants, search, selectedCuisine])

  return (
    <div className="space-y-10">
      <section className="relative isolate overflow-hidden rounded-[2rem] bg-[#173b32] px-6 py-10 text-white shadow-sm sm:px-10 sm:py-14">
        <div className="absolute -right-14 -top-20 -z-10 size-72 rounded-full bg-[#f28b45]/30 blur-3xl" />
        <div className="absolute -bottom-28 left-1/3 -z-10 size-64 rounded-full bg-[#f5d774]/20 blur-3xl" />
        <div className="max-w-2xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3 py-1.5 text-xs font-semibold tracking-wide text-[#ffe2bd]">
            <Sparkles aria-hidden="true" className="size-3.5" />
            GOOD FOOD, RIGHT AROUND CAMPUS
          </div>
          <h1 className="mt-5 text-4xl font-bold tracking-tight sm:text-5xl">
            Your next campus
            <span className="block text-[#ffd18b]">favorite is on the menu.</span>
          </h1>
          <p className="mt-4 max-w-xl text-sm leading-6 text-white/75 sm:text-base">
            Discover local campus kitchens, explore what is cooking, and find your new go-to lunch.
          </p>
          <a
            className="mt-7 inline-flex items-center gap-2 rounded-full bg-[#f28b45] px-5 py-3 text-sm font-bold text-[#2b261f] transition hover:bg-[#ffad69] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
            href="#restaurants"
          >
            Explore restaurants
            <ArrowRight aria-hidden="true" className="size-4" />
          </a>
        </div>
      </section>

      <section className="space-y-6" id="restaurants">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <p className="text-sm font-semibold text-[#d66d35]">MADE FOR YOUR BREAK</p>
            <h2 className="mt-1 text-2xl font-bold tracking-tight sm:text-3xl">
              Restaurants around you
            </h2>
            <p className="mt-2 text-sm text-muted">
              Discover participating restaurants and menus across CampusBite.
            </p>
          </div>
          <label className="relative block w-full sm:max-w-xs">
            <Search
              aria-hidden="true"
              className="absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted"
            />
            <span className="sr-only">Search restaurants</span>
            <input
              className="w-full rounded-full border border-border bg-card py-3 pl-10 pr-4 text-sm outline-none transition placeholder:text-muted focus:border-primary focus:ring-4 focus:ring-primary/10"
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search restaurants or cuisine"
              type="search"
              value={search}
            />
          </label>
        </div>

        {restaurantsQuery.isLoading ? (
          <LoadingState label="Finding CampusBite restaurants..." />
        ) : restaurantsQuery.isError ? (
          <div className="space-y-4">
            <ErrorState message="We couldn't load restaurants. Check your connection and try again." />
            <button
              className="rounded-full border border-border bg-card px-4 py-2 text-sm font-semibold hover:bg-white"
              onClick={() => void restaurantsQuery.refetch()}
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
        ) : (
          <>
            <div
              aria-label="Filter by cuisine"
              className="flex gap-2 overflow-x-auto pb-1"
              role="group"
            >
              {cuisines.map((cuisine) => (
                <button
                  aria-pressed={selectedCuisine === cuisine}
                  className={`shrink-0 rounded-full px-4 py-2 text-sm font-semibold transition ${
                    selectedCuisine === cuisine
                      ? 'bg-[#173b32] text-white'
                      : 'border border-border bg-card text-muted hover:border-[#173b32]/40 hover:text-foreground'
                  }`}
                  key={cuisine}
                  onClick={() => setSelectedCuisine(cuisine)}
                  type="button"
                >
                  {cuisine}
                </button>
              ))}
            </div>
            {visibleRestaurants.length ? (
              <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
                {visibleRestaurants.map((restaurant) => (
                  <RestaurantCard key={restaurant.id} restaurant={restaurant} />
                ))}
              </div>
            ) : (
              <EmptyState
                title="No matching restaurants"
                description="Try another search or choose a different cuisine."
              />
            )}
          </>
        )}

        <p className="flex items-center gap-2 text-xs text-muted">
          <MapPin aria-hidden="true" className="size-3.5" />
          Restaurant discovery is available across all participating campuses.
        </p>
      </section>
    </div>
  )
}

'use client'

import { useMemo, useState } from 'react'
import { ChevronDown } from 'lucide-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRouter } from 'next/navigation'
import { EmptyState } from '@/components/common/EmptyState'
import { CampusSlotsSection } from '@/components/student/CampusSlotsSection'
import { CuisineRail } from '@/components/student/CuisineRail'
import { HomeFilterBar } from '@/components/student/HomeFilterBar'
import { ShowcaseRestaurantCard } from '@/components/student/ShowcaseRestaurantCard'
import {
  filterShowcaseRestaurants,
  SHOWCASE_RESTAURANT_COUNT,
  SHOWCASE_RESTAURANTS,
  type ShowcaseDeliveryFilter,
} from '@/components/student/showcaseDemoData'
import { StudentHomeHeader } from '@/components/student/StudentHomeHeader'
import { getCampusOutletHref } from '@/components/student/campusOutletNavigation'
import { slotQueryKeys, slotsApi } from '@/services/api/client'
import { useAuthStore } from '@/store/useAuthStore'

export default function StudentHomePage() {
  const [search, setSearch] = useState('')
  const [selectedCuisine, setSelectedCuisine] = useState('All')
  const [vegetarianOnly, setVegetarianOnly] = useState(false)
  const [openSlotsOnly, setOpenSlotsOnly] = useState(false)
  const [lowFeeFirst, setLowFeeFirst] = useState(false)
  const [ratingsOnly, setRatingsOnly] = useState(false)
  const [deliveryFilter, setDeliveryFilter] = useState<ShowcaseDeliveryFilter>(
    'fast-delivery',
  )
  const [visibleCount, setVisibleCount] = useState(12)
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const campusId = user?.campus_id ?? null
  const queryClient = useQueryClient()
  const router = useRouter()
  const slotsQuery = useQuery({
    queryKey: slotQueryKeys.list(user?.id ?? null, campusId),
    queryFn: () => {
      if (!accessToken) throw new Error('Sign in to browse campus slots.')
      return slotsApi.list(accessToken, undefined, 'OPEN')
    },
    enabled: Boolean(accessToken && user?.role === 'STUDENT' && campusId !== null),
    refetchInterval: 15_000,
  })
  const joinMutation = useMutation({
    mutationFn: (slotId: number) => {
      if (!accessToken) throw new Error('Sign in to join a campus slot.')
      return slotsApi.join(accessToken, slotId)
    },
    onSuccess: async (slot) => {
      await queryClient.invalidateQueries({ queryKey: slotQueryKeys.all })
      router.push(getCampusOutletHref(slot.id, slot.restaurant_id))
    },
  })
  const campusSlots = (slotsQuery.data ?? []).filter(
    (slot) => slot.campus_id === campusId && slot.status === 'OPEN',
  )
  const visibleRestaurants = useMemo(() => {
    return filterShowcaseRestaurants(SHOWCASE_RESTAURANTS, {
      search,
      cuisine: selectedCuisine,
      vegetarianOnly,
      openSlotsOnly,
      lowFeeFirst,
      ratingsOnly,
      deliveryFilter,
    })
  }, [
    deliveryFilter,
    lowFeeFirst,
    openSlotsOnly,
    ratingsOnly,
    search,
    selectedCuisine,
    vegetarianOnly,
  ])

  const toggleDeliveryFilter = (value: Exclude<ShowcaseDeliveryFilter, null>) => {
    setDeliveryFilter((current) => (current === value ? null : value))
    setVisibleCount(12)
  }

  return (
    <div className="-mx-4 bg-white">
      <StudentHomeHeader
        onSearchChange={(value) => {
          setSearch(value)
          setVisibleCount(12)
        }}
        onToggleVegetarian={() => {
          setVegetarianOnly((current) => !current)
          setVisibleCount(12)
        }}
        search={search}
        vegetarianOnly={vegetarianOnly}
      />

      <div className="space-y-5 px-4 pb-4 pt-4">
        {user?.role === 'STUDENT' && campusId !== null ? (
          <CampusSlotsSection
            hasError={slotsQuery.isError}
            isLoading={slotsQuery.isLoading}
            joinError={joinMutation.isError}
            joiningSlotId={joinMutation.isPending ? joinMutation.variables : null}
            onJoin={(slotId) => joinMutation.mutate(slotId)}
            onRetry={() => void slotsQuery.refetch()}
            showCreateAction={false}
            slots={campusSlots}
          />
        ) : null}

        <div
          aria-label="Food delivery preferences"
          className="grid grid-cols-2 rounded-full bg-[#F4F5F7] p-1"
          role="group"
        >
          {[
            { label: 'MIN ₹100 ORDER', value: 'minimum-order' as const },
            { label: 'FAST DELIVERY', value: 'fast-delivery' as const },
          ].map((filter) => (
            <button
              aria-pressed={deliveryFilter === filter.value}
              className={`min-h-10 rounded-full px-2 text-xs font-extrabold transition ${
                deliveryFilter === filter.value
                  ? 'bg-white text-[#FF5200] shadow-[0_1px_5px_rgba(2,6,12,0.12)]'
                  : 'text-[#02060C]'
              }`}
              key={filter.value}
              onClick={() => toggleDeliveryFilter(filter.value)}
              style={{ fontSize: '12px', fontWeight: 800 }}
              type="button"
            >
              {filter.label}
            </button>
          ))}
        </div>

        <CuisineRail
          onSelectCategory={(category) => {
            setSelectedCuisine((current) => (current === category ? 'All' : category))
            setVisibleCount(12)
          }}
          selectedCategory={selectedCuisine}
        />

        <HomeFilterBar
          fastDeliveryOnly={deliveryFilter === 'fast-delivery'}
          lowFeeFirst={lowFeeFirst}
          onToggleFastDelivery={() => toggleDeliveryFilter('fast-delivery')}
          onToggleFilter={() => {
            setOpenSlotsOnly((selected) => !selected)
            setVisibleCount(12)
          }}
          onToggleRatings={() => {
            setRatingsOnly((selected) => !selected)
            setVisibleCount(12)
          }}
          onToggleSort={() => {
            setLowFeeFirst((selected) => !selected)
            setVisibleCount(12)
          }}
          onToggleVegetarian={() => {
            setVegetarianOnly((selected) => !selected)
            setVisibleCount(12)
          }}
          openSlotsOnly={openSlotsOnly}
          ratingsOnly={ratingsOnly}
          vegetarianOnly={vegetarianOnly}
        />

        <section aria-label="Demo restaurants" className="space-y-2" id="restaurants">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-lg font-extrabold tracking-tight text-[#02060C]">
              Top 900+ restaurants to explore
            </h2>
            <span className="shrink-0 text-[10px] font-semibold text-[#686B78]">
              {Math.min(visibleCount, visibleRestaurants.length)} / {visibleRestaurants.length}
            </span>
          </div>

          {visibleRestaurants.length ? (
            <div className="divide-y divide-[#E5E7EB] border-y border-[#E5E7EB]">
              {visibleRestaurants.slice(0, visibleCount).map((restaurant) => (
                <ShowcaseRestaurantCard key={restaurant.id} restaurant={restaurant} />
              ))}
            </div>
          ) : (
            <EmptyState
              title="No matching demo restaurants"
              description="Try another search or filter. Live campus restaurants are available in CampusBite."
            />
          )}

          {visibleCount < visibleRestaurants.length ? (
            <button
              className="flex min-h-10 w-full items-center justify-center gap-2 rounded-xl border border-[#E5E7EB] bg-white text-sm font-bold text-[#02060C] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF5200]"
              onClick={() => setVisibleCount((current) => current + 12)}
              type="button"
            >
              Show more
              <ChevronDown aria-hidden="true" className="size-4 text-[#686B78]" />
            </button>
          ) : null}
          <p className="pt-1 text-center text-[9px] leading-4 text-[#686B78]">
            {SHOWCASE_RESTAURANT_COUNT}+ illustrative demo listings, ratings, fees and pickup
            points. No discounts or real ordering.
          </p>
        </section>
      </div>
    </div>
  )
}

'use client'

import { Suspense, useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import Image from 'next/image'
import { MapPin } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { useRouter, useSearchParams } from 'next/navigation'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
import { CampusBiteHeader } from '@/components/student/CampusBiteHeader'
import { CampusOutletCartBar } from '@/components/student/CampusOutletCartBar'
import { CampusOutletDirectory } from '@/components/student/CampusOutletDirectory'
import {
  CampusOutletMenu,
  type CampusMenuFilter,
} from '@/components/student/CampusOutletMenu'
import { CampusOutletSummaryCard } from '@/components/student/CampusOutletSummaryCard'
import { clearCartSpecialInstructions } from '@/components/student/cartSpecialInstructions'
import {
  getCampusOutletDirectoryHref,
} from '@/components/student/campusOutletNavigation'
import {
  restaurantQueryKeys,
  restaurantsApi,
  slotQueryKeys,
  slotsApi,
} from '@/services/api/client'
import { useAuthStore } from '@/store/useAuthStore'
import { useCartStore } from '@/store/useCartStore'
import type { MenuItemRead, RestaurantRead } from '@/types/api'

type RestaurantWithDiet = RestaurantRead & {
  isVegetarian?: boolean
  is_vegetarian?: boolean
}

const emptyQuantities: Record<string, number> = {}

function isRestaurantVegetarian(restaurant: RestaurantRead): boolean {
  const outlet = restaurant as RestaurantWithDiet
  return outlet.isVegetarian === true || outlet.is_vegetarian === true
}

function matchesSearch(search: string, values: Array<string | number | null | undefined>): boolean {
  const query = search.trim().toLocaleLowerCase()
  return (
    query.length === 0 ||
    values.some((value) => String(value ?? '').toLocaleLowerCase().includes(query))
  )
}

function formatRemainingTime(expiresAt: string, now: number): string {
  if (now === 0) return 'Calculating…'
  const expiry = new Date(expiresAt).getTime()
  if (!Number.isFinite(expiry)) return 'Unavailable'
  const remainingSeconds = Math.max(0, Math.ceil((expiry - now) / 1000))
  const minutes = Math.floor(remainingSeconds / 60)
  const seconds = remainingSeconds % 60
  return `${minutes}m ${seconds.toString().padStart(2, '0')}s`
}

function formatPickupStart(startsAt: string): string {
  const start = new Date(startsAt)
  return Number.isNaN(start.getTime())
    ? 'Unavailable'
    : start.toLocaleString(undefined, {
        dateStyle: 'short',
        timeStyle: 'short',
      })
}

function readRouteSelection(searchString: string): {
  slotId: number | null
  outletId: number | null
} {
  const search = new URLSearchParams(searchString)
  const parseId = (value: string | null) => {
    if (!value) return null
    const id = Number(value)
    return Number.isSafeInteger(id) && id > 0 ? id : null
  }
  return {
    slotId: parseId(search.get('slotId')),
    outletId: parseId(search.get('outletId')),
  }
}

export default function CampusOutletsPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading campus outlets..." />}>
      <CampusOutletsContent />
    </Suspense>
  )
}

function CampusOutletsContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const routeSelection = useMemo(
    () => readRouteSelection(searchParams.toString()),
    [searchParams],
  )
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const userId = user?.id ?? null
  const campusId = user?.campus_id ?? null
  const quantities = useCartStore((state) => state.quantities)
  const cartUserId = useCartStore((state) => state.userId)
  const cartSlotId = useCartStore((state) => state.slotId)
  const cartRestaurantId = useCartStore((state) => state.restaurantId)
  const bindContext = useCartStore((state) => state.bindContext)
  const increment = useCartStore((state) => state.increment)
  const decrement = useCartStore((state) => state.decrement)
  const [search, setSearch] = useState('')
  const [vegetarianOnly, setVegetarianOnly] = useState(false)
  const [menuFilter, setMenuFilter] = useState<CampusMenuFilter>('ALL')
  const [now, setNow] = useState(0)

  useEffect(() => {
    const intervalId = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(intervalId)
  }, [])

  const restaurantsQuery = useQuery({
    queryKey: restaurantQueryKeys.list(userId),
    queryFn: () => restaurantsApi.list(accessToken ?? ''),
    enabled: Boolean(accessToken && user?.role === 'STUDENT' && campusId !== null),
  })
  const slotsQuery = useQuery({
    queryKey: [...slotQueryKeys.list(userId, campusId), 'outlets-open-slots'],
    queryFn: () => slotsApi.list(accessToken ?? '', undefined, 'OPEN'),
    enabled: Boolean(accessToken && user?.role === 'STUDENT' && campusId !== null),
    refetchInterval: 15_000,
  })

  const campusRestaurants = useMemo(
    () =>
      (restaurantsQuery.data ?? []).filter(
        (restaurant) => restaurant.campus_id === campusId,
      ),
    [campusId, restaurantsQuery.data],
  )
  const availableRestaurants = useMemo(
    () => campusRestaurants.filter((restaurant) => restaurant.is_active),
    [campusRestaurants],
  )
  const joinedOpenSlots = useMemo(
    () =>
      (slotsQuery.data ?? []).filter(
        (slot) =>
          slot.campus_id === campusId &&
          slot.status === 'OPEN' &&
          slot.is_joined,
      ),
    [campusId, slotsQuery.data],
  )
  const cartJoinedSlot = joinedOpenSlots.find(
    (slot) =>
      userId !== null &&
      cartUserId === userId &&
      cartSlotId === slot.id &&
      cartRestaurantId === slot.restaurant_id,
  )
  const requestedSlot = joinedOpenSlots.find(
    (slot) => slot.id === routeSelection.slotId,
  )
  const preferredSlot = requestedSlot ?? cartJoinedSlot ?? joinedOpenSlots[0]
  const requestedOutletIsAvailable = availableRestaurants.some(
    (outlet) => outlet.id === routeSelection.outletId,
  )
  const defaultRestaurantId = requestedOutletIsAvailable
    ? routeSelection.outletId
    : preferredSlot?.restaurant_id ?? availableRestaurants[0]?.id ?? null
  const selectedOutletId = defaultRestaurantId
  const restaurant =
    availableRestaurants.find((item) => item.id === selectedOutletId) ?? null
  const activeSlotCandidate =
    restaurant === null
      ? null
      : routeSelection.slotId !== null
        ? joinedOpenSlots.find(
            (slot) =>
              slot.id === routeSelection.slotId &&
              slot.restaurant_id === restaurant.id,
          ) ?? null
        : joinedOpenSlots.find((slot) => slot.restaurant_id === restaurant.id) ?? null
  const activeSlot =
    activeSlotCandidate &&
    (now === 0 || new Date(activeSlotCandidate.expires_at).getTime() > now)
      ? activeSlotCandidate
      : null

  const menuQuery = useQuery({
    queryKey: restaurantQueryKeys.menu(userId, campusId, restaurant?.id ?? 0),
    queryFn: () => {
      if (!accessToken || !restaurant) {
        throw new Error('Choose a campus outlet to load its menu.')
      }
      return restaurantsApi.menu(accessToken, restaurant.id)
    },
    enabled: Boolean(
      accessToken &&
        user?.role === 'STUDENT' &&
        campusId !== null &&
        restaurant &&
        activeSlot,
    ),
  })

  const visibleRestaurants = useMemo(
    () =>
      availableRestaurants.filter(
        (outlet) =>
          matchesSearch(search, [
            outlet.name,
            outlet.cuisine_type,
            outlet.pickup_point_name,
            outlet.campus_name,
          ]) &&
          (!vegetarianOnly || isRestaurantVegetarian(outlet)),
      ),
    [availableRestaurants, search, vegetarianOnly],
  )
  const cartMatchesActiveSlot = Boolean(
    activeSlot &&
      userId !== null &&
      cartUserId === userId &&
      cartSlotId === activeSlot.id &&
      cartRestaurantId === activeSlot.restaurant_id,
  )
  const cartQuantities = cartMatchesActiveSlot ? quantities : emptyQuantities
  const canAddItems = Boolean(
    activeSlot &&
      userId !== null &&
    now > 0 &&
      slotsQuery.isSuccess &&
      !slotsQuery.isError,
  )

  const prepareCartContext = (): boolean => {
    if (!activeSlot || userId === null) return false
    const alreadyBound =
      cartUserId === userId &&
      cartSlotId === activeSlot.id &&
      cartRestaurantId === activeSlot.restaurant_id
    if (!alreadyBound) {
      if (cartUserId !== null && cartSlotId !== null && cartRestaurantId !== null) {
        clearCartSpecialInstructions({
          userId: cartUserId,
          slotId: cartSlotId,
          restaurantId: cartRestaurantId,
        })
      }
      bindContext(userId, activeSlot.id, activeSlot.restaurant_id)
    }
    return true
  }
  const addItem = (item: MenuItemRead) => {
    if (!item.is_available || !canAddItems || !prepareCartContext()) return
    increment(item.id)
  }
  const decrementItem = (item: MenuItemRead) => {
    if (canAddItems && cartMatchesActiveSlot) decrement(item.id)
  }

  const countdown = activeSlot
    ? formatRemainingTime(activeSlot.expires_at, now)
    : null
  const menuItemCount = menuQuery.isSuccess
    ? menuQuery.data.length
    : restaurant?.available_menu_item_count ?? 0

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
        className="relative z-10 space-y-3 px-4 pb-[160px] pt-5"
        style={{
          backgroundImage:
            'linear-gradient(to bottom, transparent 0, transparent 18px, #fff 82px)',
        }}
      >
        {slotsQuery.isLoading ? (
          <p
            className="rounded-xl border border-[#F2D1C4] bg-white/90 p-3 text-xs text-[#635B56]"
            id="outlet-order-gate-note"
          >
            Checking for an active campus slot…
          </p>
        ) : slotsQuery.isError ? (
          <div
            className="space-y-2 rounded-xl border border-red-200 bg-red-50 p-3"
            id="outlet-order-gate-note"
          >
            <ErrorState message="We couldn't verify an active slot. Ordering is disabled until slot availability can be checked." />
            <button
              className="min-h-9 rounded-lg border border-red-300 bg-white px-3 text-xs font-bold text-red-800"
              onClick={() => void slotsQuery.refetch()}
              type="button"
            >
              Retry slot check
            </button>
          </div>
        ) : null}

        {!activeSlot ? (
          <>
            <section
              aria-labelledby="outlet-slot-prompt-heading"
              className="space-y-3 rounded-[16px] border border-[#FFC8B0] bg-[#FFF7F2] p-4"
              id="outlet-order-gate-note"
            >
              <div>
                <h1
                  className="text-base font-extrabold text-[#27170F]"
                  id="outlet-slot-prompt-heading"
                >
                  Start with a campus slot
                </h1>
                <p className="mt-1 text-xs leading-5 text-[#635B56]">
                  Create a slot or join an open one to see its pickup details and order menu.
                </p>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <Link
                  className="inline-flex min-h-10 items-center justify-center rounded-full bg-[#FF5200] px-3 text-center text-xs font-extrabold text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF5200]"
                  href="/student/slots"
                >
                  Create a slot
                </Link>
                <Link
                  className="inline-flex min-h-10 items-center justify-center rounded-full border border-[#FF8A5E] bg-white px-3 text-center text-xs font-extrabold text-[#E9470B] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF5200]"
                  href="/student/slots"
                >
                  Join an open slot
                </Link>
              </div>
            </section>

            {restaurantsQuery.isLoading ? (
              <LoadingState label="Loading campus outlets..." />
            ) : restaurantsQuery.isError ? (
              <div className="space-y-3">
                <ErrorState message="Campus outlets could not be loaded." />
                <button
                  className="min-h-9 rounded-lg border border-[#E8DAD5] bg-white px-3 text-xs font-bold"
                  onClick={() => void restaurantsQuery.refetch()}
                  type="button"
                >
                  Retry outlets
                </button>
              </div>
            ) : (
              <CampusOutletDirectory
                onSelect={(outletId) =>
                  router.replace(getCampusOutletDirectoryHref(outletId))
                }
                restaurants={visibleRestaurants}
                selectedRestaurantId={routeSelection.outletId}
              />
            )}
          </>
        ) : restaurant ? (
          <>
            <Link
              className="inline-flex min-h-8 items-center gap-1.5 text-xs font-semibold text-[#E9470B] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF5200]"
              href="/student/slots"
            >
              <span aria-hidden="true">←</span>
              All campus slots
            </Link>

            <CampusOutletSummaryCard
              activeSlot={activeSlot}
              countdown={countdown}
              menuItemCount={menuItemCount}
              restaurant={restaurant}
            />

            <section className="rounded-[14px] border border-[#F2D1C4] bg-white/90 p-3.5">
              <p className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-[0.08em] text-[#E9470B]">
                <MapPin aria-hidden="true" className="size-3.5" />
                Pickup preference
              </p>
              <p className="mt-1 text-sm font-bold text-[#17120F]">
                {restaurant.pickup_point_name || restaurant.campus_name}
              </p>
              <p className="mt-1 text-[10px] leading-4 text-[#635B56]">
                Slot starts {formatPickupStart(activeSlot.starts_at)} ·{' '}
                {activeSlot.duration_minutes} minutes. Pickup is coordinated at this campus point.
              </p>
            </section>

            <div id="menu-items">
              {menuQuery.isLoading ? (
                <LoadingState label="Loading outlet menu..." />
              ) : menuQuery.isError ? (
                <div className="space-y-3">
                  <ErrorState message="The outlet menu could not be loaded." />
                  <button
                    className="min-h-9 rounded-lg border border-[#E8DAD5] bg-white px-3 text-xs font-bold"
                    onClick={() => void menuQuery.refetch()}
                    type="button"
                  >
                    Retry menu
                  </button>
                </div>
              ) : menuQuery.data?.length ? (
                <CampusOutletMenu
                  canAddItems={canAddItems}
                  disabledDescriptionId="outlet-order-gate-note"
                  filter={menuFilter}
                  items={menuQuery.data}
                  onAdd={addItem}
                  onDecrement={decrementItem}
                  onFilterChange={setMenuFilter}
                  onIncrement={addItem}
                  onSearchChange={setSearch}
                  quantities={cartQuantities}
                  search={search}
                  vegetarianOnly={vegetarianOnly}
                />
              ) : (
                <EmptyState
                  title="No menu items listed"
                  description="This outlet has no available menu items right now."
                />
              )}
            </div>
          </>
        ) : restaurantsQuery.isLoading ? (
          <LoadingState label="Loading campus outlets..." />
        ) : restaurantsQuery.isError ? (
          <div className="space-y-3">
            <ErrorState message="Campus outlets could not be loaded." />
            <button
              className="min-h-9 rounded-lg border border-[#E8DAD5] bg-white px-3 text-xs font-bold"
              onClick={() => void restaurantsQuery.refetch()}
              type="button"
            >
              Retry outlets
            </button>
          </div>
        ) : (
          <EmptyState
            title="No campus outlets available"
            description="There are no active outlets available for this campus yet."
          />
        )}

        {restaurant && activeSlot && userId !== null && canAddItems && menuQuery.data ? (
          <CampusOutletCartBar
            menuItems={menuQuery.data}
            restaurant={restaurant}
            slot={activeSlot}
            userId={userId}
          />
        ) : null}
      </div>
    </div>
  )
}

'use client'

import { useCallback, useMemo, useState } from 'react'
import Link from 'next/link'
import { useParams } from 'next/navigation'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft } from 'lucide-react'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
import { AddToCartButton } from '@/components/student/AddToCartButton'
import { DietFilterChips } from '@/components/student/DietFilterChips'
import { DishSearchInput } from '@/components/student/DishSearchInput'
import { FloatingCartBar } from '@/components/student/FloatingCartBar'
import { getCampusOutletHref } from '@/components/student/campusOutletNavigation'
import { RestaurantSummaryCard } from '@/components/student/RestaurantSummaryCard'
import { SpecialInstructionsSheet } from '@/components/student/SpecialInstructionsSheet'
import {
  clearCartSpecialInstructions,
  getCartSpecialInstructions,
  setCartSpecialInstructions,
} from '@/components/student/cartSpecialInstructions'
import {
  restaurantQueryKeys,
  restaurantsApi,
  slotQueryKeys,
  slotsApi,
} from '@/services/api/client'
import { useAuthStore } from '@/store/useAuthStore'
import { useCartStore } from '@/store/useCartStore'
import type { MenuItemRead } from '@/types/api'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
})

export default function RestaurantDetailPage() {
  const params = useParams<{ restaurantId: string }>()
  const restaurantId = Number(params.restaurantId)
  const validRestaurantId = Number.isSafeInteger(restaurantId) && restaurantId > 0
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const userId = user?.id ?? null
  const campusId = user?.campus_id ?? null
  const hasAuthContext = Boolean(accessToken && userId !== null && campusId !== null)
  const quantities = useCartStore((state) => state.quantities)
  const cartUserId = useCartStore((state) => state.userId)
  const cartSlotId = useCartStore((state) => state.slotId)
  const cartRestaurantId = useCartStore((state) => state.restaurantId)
  const bindContext = useCartStore((state) => state.bindContext)
  const setQuantity = useCartStore((state) => state.setQuantity)
  const increment = useCartStore((state) => state.increment)
  const decrement = useCartStore((state) => state.decrement)
  const [dishSearch, setDishSearch] = useState('')
  const [selectedItem, setSelectedItem] = useState<MenuItemRead | null>(null)
  const closeInstructions = useCallback(() => setSelectedItem(null), [])

  const restaurantQuery = useQuery({
    queryKey: restaurantQueryKeys.detail(userId, campusId, restaurantId),
    queryFn: () => {
      if (!accessToken || userId === null || campusId === null) {
        throw new Error('Sign in with a campus account to view this restaurant.')
      }
      return restaurantsApi.get(accessToken, restaurantId)
    },
    enabled: Boolean(hasAuthContext && validRestaurantId),
  })
  const menuQuery = useQuery({
    queryKey: restaurantQueryKeys.menu(userId, campusId, restaurantId),
    queryFn: () => {
      if (!accessToken || userId === null || campusId === null) {
        throw new Error('Sign in with a campus account to view this menu.')
      }
      return restaurantsApi.menu(accessToken, restaurantId)
    },
    enabled: Boolean(hasAuthContext && validRestaurantId && restaurantQuery.data),
  })
  const slotsQuery = useQuery({
    queryKey: [
      ...slotQueryKeys.list(userId, campusId),
      'OPEN',
      restaurantId,
    ],
    queryFn: () => {
      if (!accessToken || userId === null || campusId === null) {
        throw new Error('Sign in with a campus account to view campus slots.')
      }
      return slotsApi.list(accessToken, restaurantId, 'OPEN')
    },
    enabled: Boolean(hasAuthContext && validRestaurantId && restaurantQuery.data),
    refetchInterval: 15_000,
  })

  const restaurant = restaurantQuery.data
  const activeSlots = slotsQuery.data?.filter(
    (slot) => slot.is_joined && slot.status === 'OPEN',
  )
  const cartSlot = activeSlots?.find(
    (slot) =>
      userId !== null &&
      cartUserId === userId &&
      cartRestaurantId === restaurantId &&
      slot.id === cartSlotId,
  )
  const activeSlot = cartSlot ?? activeSlots?.[0]
  const cartMatchesActiveSlot = Boolean(
    activeSlot &&
      userId !== null &&
      cartUserId === userId &&
      cartSlotId === activeSlot.id &&
      cartRestaurantId === restaurantId,
  )
  const visibleMenuItems = useMemo(() => {
    const normalizedSearch = dishSearch.trim().toLocaleLowerCase()
    return (menuQuery.data ?? []).filter((item) =>
      `${item.name} ${item.description ?? ''}`.toLocaleLowerCase().includes(normalizedSearch),
    )
  }, [dishSearch, menuQuery.data])

  const prepareCartContext = () => {
    if (!activeSlot || userId === null || restaurantId <= 0) return false
    const alreadyBound =
      cartUserId === userId &&
      cartSlotId === activeSlot.id &&
      cartRestaurantId === restaurantId
    if (!alreadyBound) {
      if (cartUserId !== null && cartSlotId !== null && cartRestaurantId !== null) {
        clearCartSpecialInstructions({
          userId: cartUserId,
          slotId: cartSlotId,
          restaurantId: cartRestaurantId,
        })
      }
      bindContext(userId, activeSlot.id, restaurantId)
    }
    return true
  }

  const openInstructions = (item: MenuItemRead) => {
    if (!activeSlot || userId === null) return
    setSelectedItem(item)
  }
  const addItem = (item: MenuItemRead, quantity: number, instructions: string) => {
    if (!activeSlot || userId === null || !prepareCartContext()) return
    setCartSpecialInstructions(
      { userId, slotId: activeSlot.id, restaurantId },
      item.id,
      instructions,
    )
    setQuantity(item.id, quantity)
    setSelectedItem(null)
  }
  const decrementItem = (item: MenuItemRead, quantity: number) => {
    if (quantity <= 1 && activeSlot && userId !== null) {
      setCartSpecialInstructions(
        { userId, slotId: activeSlot.id, restaurantId },
        item.id,
        '',
      )
    }
    decrement(item.id)
  }

  if (!validRestaurantId) {
    return <ErrorState message="This restaurant link is not valid." />
  }
  if (restaurantQuery.isLoading) {
    return <LoadingState label="Opening the restaurant menu..." />
  }
  if (restaurantQuery.isError || !restaurant) {
    return (
      <div className="space-y-5">
        <Link
          className="inline-flex items-center gap-2 text-sm font-semibold text-swiggy-orange"
          href="/student/home"
        >
          <ArrowLeft aria-hidden="true" className="size-4" />
          Back to restaurants
        </Link>
        <ErrorState message="We couldn't find this participating restaurant." />
      </div>
    )
  }

  const canAddItems = Boolean(activeSlot && userId !== null)

  return (
    <div className="space-y-6">
      <Link
        className="inline-flex items-center gap-2 text-sm font-semibold text-swiggy-orange"
        href="/student/home"
      >
        <ArrowLeft aria-hidden="true" className="size-4" />
        All restaurants
      </Link>

      <RestaurantSummaryCard
        hasActiveSlot={Boolean(activeSlot)}
        restaurant={restaurant}
      />

      {slotsQuery.isError ? (
        <div className="space-y-3">
          <ErrorState message="We couldn't check for your open slots. Please try again." />
          <p className="text-sm text-swiggy-muted" id="slot-add-disabled-reason">
            Adding items is disabled until your open slots can be checked.
          </p>
          <button
            className="rounded-full border border-swiggy-border bg-white px-4 py-2 text-sm font-semibold"
            onClick={() => void slotsQuery.refetch()}
            type="button"
          >
            Try again
          </button>
        </div>
      ) : slotsQuery.isPending ? (
        <p className="text-sm text-swiggy-muted" id="slot-add-disabled-reason">
          Checking your open slots…
        </p>
      ) : !activeSlot ? (
        <p className="rounded-xl bg-swiggy-orange-soft p-3 text-sm text-swiggy-ink" id="slot-add-disabled-reason">
          Join an open slot for this restaurant to add items.{' '}
          <Link className="font-bold text-swiggy-orange underline" href="/student/slots">
            Find a slot
          </Link>
        </p>
      ) : null}

      <section
        aria-labelledby="restaurant-menu-heading"
        className="space-y-4"
        id="menu-items"
      >
        <div>
          <h2
            className="text-xl font-extrabold text-swiggy-ink"
            id="restaurant-menu-heading"
          >
            Explore the menu
          </h2>
          <p className="mt-1 text-sm text-swiggy-muted">
            Availability is shown for each item and may change.
          </p>
        </div>

        <DishSearchInput onChange={setDishSearch} value={dishSearch} />
        <DietFilterChips context="Restaurant menu" />

        {menuQuery.isLoading ? (
          <LoadingState label="Loading menu items..." />
        ) : menuQuery.isError ? (
          <div className="space-y-4">
            <ErrorState message="We couldn't load this menu. Please try again." />
            <button
              className="rounded-full border border-swiggy-border bg-white px-4 py-2 text-sm font-semibold"
              onClick={() => void menuQuery.refetch()}
              type="button"
            >
              Try again
            </button>
          </div>
        ) : menuQuery.data?.length ? visibleMenuItems.length ? (
          <div className="space-y-3">
            {visibleMenuItems.map((item) => {
              const quantity = cartMatchesActiveSlot
                ? quantities[String(item.id)] ?? 0
                : 0
              return (
                <article
                  className="flex items-start justify-between gap-3 rounded-2xl border border-swiggy-border bg-white p-4"
                  key={item.id}
                >
                  <div className="min-w-0">
                    <h3 className="font-bold text-swiggy-ink">{item.name}</h3>
                    <p className="mt-1 text-sm text-swiggy-muted">
                      {item.description || 'Description not provided.'}
                    </p>
                    <p className="mt-2 text-sm font-semibold text-swiggy-ink">
                      {currency.format(Number(item.price))}
                    </p>
                  </div>
                  <AddToCartButton
                    canAdd={canAddItems}
                    disabledDescriptionId="slot-add-disabled-reason"
                    isAvailable={item.is_available}
                    itemName={item.name}
                    onAdd={() => openInstructions(item)}
                    onDecrement={() => decrementItem(item, quantity)}
                    onIncrement={() => increment(item.id)}
                    quantity={quantity}
                  />
                </article>
              )
            })}
          </div>
        ) : (
          <EmptyState
            title="No dishes match your search"
            description="Try searching for a different dish."
          />
        ) : (
          <EmptyState
            title="No menu items listed"
            description="Please check back later."
          />
        )}
      </section>

      {activeSlot && userId !== null && menuQuery.data ? (
        <FloatingCartBar
          href={getCampusOutletHref(activeSlot.id, activeSlot.restaurant_id)}
          menuItems={menuQuery.data}
          restaurantId={restaurantId}
          restaurantName={restaurant.name}
          slotId={activeSlot.id}
          userId={userId}
        />
      ) : null}
      {menuQuery.data?.length ? (
        <a
          className="fixed bottom-[calc(156px+env(safe-area-inset-bottom))] z-30 grid size-14 place-items-center rounded-full bg-swiggy-orange text-[10px] font-extrabold text-white shadow-fab focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
          href="#menu-items"
          style={{ right: 'max(16px, calc(50vw - 199px))' }}
        >
          ITEMS
          <span className="sr-only">{menuQuery.data.length} menu items</span>
        </a>
      ) : null}
      {selectedItem ? (
        <SpecialInstructionsSheet
          initialInstructions={
            cartMatchesActiveSlot && activeSlot && userId !== null
              ? getCartSpecialInstructions(
                  { userId, slotId: activeSlot.id, restaurantId },
                  selectedItem.id,
                )
              : ''
          }
          initialQuantity={1}
          item={selectedItem}
          key={selectedItem.id}
          onAdd={(quantity, instructions) => {
            addItem(selectedItem, quantity, instructions)
          }}
          onClose={closeInstructions}
        />
      ) : null}
    </div>
  )
}

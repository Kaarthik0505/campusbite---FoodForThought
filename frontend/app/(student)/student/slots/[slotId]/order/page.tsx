'use client'

import Link from 'next/link'
import { useParams, useRouter } from 'next/navigation'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { LoadingState } from '@/components/common/LoadingState'
import { AddToCartButton } from '@/components/student/AddToCartButton'
import { DietFilterChips } from '@/components/student/DietFilterChips'
import { DishSearchInput } from '@/components/student/DishSearchInput'
import { FloatingCartBar } from '@/components/student/FloatingCartBar'
import { RestaurantSummaryCard } from '@/components/student/RestaurantSummaryCard'
import { SpecialInstructionsSheet } from '@/components/student/SpecialInstructionsSheet'
import { getCampusOutletHref } from '@/components/student/campusOutletNavigation'
import {
  clearCartSpecialInstructions,
  getCartSpecialInstructions,
  setCartSpecialInstructions,
} from '@/components/student/cartSpecialInstructions'
import {
  orderQueryKeys,
  ordersApi,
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

export default function SlotOrderPage() {
  const params = useParams<{ slotId: string }>()
  const router = useRouter()
  const queryClient = useQueryClient()
  const slotId = Number(params.slotId)
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const quantities = useCartStore((state) => state.quantities)
  const cartUserId = useCartStore((state) => state.userId)
  const cartSlotId = useCartStore((state) => state.slotId)
  const cartRestaurantId = useCartStore((state) => state.restaurantId)
  const bindContext = useCartStore((state) => state.bindContext)
  const setQuantity = useCartStore((state) => state.setQuantity)
  const increment = useCartStore((state) => state.increment)
  const decrement = useCartStore((state) => state.decrement)
  const removeItem = useCartStore((state) => state.removeItem)
  const clearCart = useCartStore((state) => state.clearCart)
  const [dishSearch, setDishSearch] = useState('')
  const [selectedItem, setSelectedItem] = useState<MenuItemRead | null>(null)
  const closeInstructions = useCallback(() => setSelectedItem(null), [])
  const validSlotId = Number.isSafeInteger(slotId) && slotId > 0
  const userId = user?.id ?? null
  const campusId = user?.campus_id ?? null

  const slotQuery = useQuery({
    queryKey: slotQueryKeys.detail(userId, campusId, slotId),
    queryFn: () => slotsApi.get(accessToken ?? '', slotId),
    enabled: Boolean(
      accessToken && user?.role === 'STUDENT' && campusId !== null && validSlotId,
    ),
    refetchInterval: 15_000,
  })
  const restaurantId = slotQuery.data?.restaurant_id
  const restaurantQuery = useQuery({
    queryKey: restaurantQueryKeys.detail(userId, campusId, restaurantId ?? 0),
    queryFn: () => restaurantsApi.get(accessToken ?? '', restaurantId ?? 0),
    enabled: Boolean(
      accessToken && userId !== null && campusId !== null && restaurantId,
    ),
  })
  const menuQuery = useQuery({
    queryKey: restaurantQueryKeys.menu(userId, campusId, restaurantId ?? 0),
    queryFn: () => restaurantsApi.menu(accessToken ?? '', restaurantId ?? 0),
    enabled: Boolean(accessToken && userId !== null && campusId !== null && restaurantId),
  })

  useEffect(() => {
    if (userId === null || !slotQuery.data) return
    const alreadyBound =
      cartUserId === userId &&
      cartSlotId === slotQuery.data.id &&
      cartRestaurantId === slotQuery.data.restaurant_id
    if (!alreadyBound) {
      if (cartUserId !== null && cartSlotId !== null && cartRestaurantId !== null) {
        clearCartSpecialInstructions({
          userId: cartUserId,
          slotId: cartSlotId,
          restaurantId: cartRestaurantId,
        })
      }
      clearCartSpecialInstructions({
        userId,
        slotId: slotQuery.data.id,
        restaurantId: slotQuery.data.restaurant_id,
      })
      bindContext(userId, slotQuery.data.id, slotQuery.data.restaurant_id)
    }
  }, [
    bindContext,
    cartRestaurantId,
    cartSlotId,
    cartUserId,
    slotQuery.data,
    userId,
  ])

  const cartMatchesContext = Boolean(
    slotQuery.data &&
      userId !== null &&
      cartUserId === userId &&
      cartSlotId === slotQuery.data.id &&
      cartRestaurantId === slotQuery.data.restaurant_id,
  )
  const selectedItems = Object.entries(cartMatchesContext ? quantities : {}).map(
    ([menuItemId, quantity]) => {
      const itemId = Number(menuItemId)
      const item = menuQuery.data?.find((menuItem) => menuItem.id === itemId)
      return { itemId, quantity, item }
    },
  )
  const visibleMenuItems = useMemo(() => {
    const normalizedSearch = dishSearch.trim().toLocaleLowerCase()
    return (menuQuery.data ?? []).filter((item) =>
      `${item.name} ${item.description ?? ''}`.toLocaleLowerCase().includes(normalizedSearch),
    )
  }, [dishSearch, menuQuery.data])
  const suggestedItems = (menuQuery.data ?? [])
    .filter(
      (item) =>
        item.is_available &&
        !selectedItems.some((selected) => selected.itemId === item.id),
    )
    .slice(0, 3)
  const canSubmit =
    slotQuery.data?.status === 'OPEN' &&
    slotQuery.data.is_joined &&
    selectedItems.length > 0 &&
    selectedItems.every(({ item }) => item?.is_available === true)

  const createOrderMutation = useMutation({
    mutationFn: () => {
      if (!userId || !slotQuery.data) {
        throw new Error('An active student slot is required to place an order.')
      }
      const scope = {
        userId,
        slotId: slotQuery.data.id,
        restaurantId: slotQuery.data.restaurant_id,
      }
      return ordersApi.create(accessToken ?? '', {
        slot_id: slotId,
        items: selectedItems.map(({ itemId, quantity }) => ({
          menu_item_id: itemId,
          quantity,
          special_instructions:
            getCartSpecialInstructions(scope, itemId) || null,
        })),
      })
    },
    onSuccess: async (order) => {
      if (userId !== null && slotQuery.data) {
        clearCartSpecialInstructions({
          userId,
          slotId: slotQuery.data.id,
          restaurantId: slotQuery.data.restaurant_id,
        })
      }
      clearCart()
      await queryClient.invalidateQueries({ queryKey: orderQueryKeys.all })
      router.push(`/student/orders/${order.id}`)
    },
  })

  const onAddItem = (item: MenuItemRead, quantity: number, instructions: string) => {
    if (userId === null || !slotQuery.data) return
    setCartSpecialInstructions(
      {
        userId,
        slotId: slotQuery.data.id,
        restaurantId: slotQuery.data.restaurant_id,
      },
      item.id,
      instructions,
    )
    setQuantity(item.id, quantity)
    setSelectedItem(null)
  }
  const decrementItem = (item: MenuItemRead, quantity: number) => {
    if (quantity <= 1 && userId !== null && slotQuery.data) {
      setCartSpecialInstructions(
        {
          userId,
          slotId: slotQuery.data.id,
          restaurantId: slotQuery.data.restaurant_id,
        },
        item.id,
        '',
      )
    }
    decrement(item.id)
  }
  const removeCartItem = (itemId: number) => {
    if (userId !== null && slotQuery.data) {
      setCartSpecialInstructions(
        {
          userId,
          slotId: slotQuery.data.id,
          restaurantId: slotQuery.data.restaurant_id,
        },
        itemId,
        '',
      )
    }
    removeItem(itemId)
  }

  if (!validSlotId) return <ErrorState message="This slot link is not valid." />
  if (slotQuery.isLoading) return <LoadingState label="Opening this campus slot..." />
  if (slotQuery.isError || !slotQuery.data) {
    return (
      <div className="space-y-5">
        <Link className="text-sm font-semibold text-swiggy-orange" href="/student/slots">
          Back to campus slots
        </Link>
        <ErrorState message="We couldn't find this slot on your campus." />
      </div>
    )
  }

  const slot = slotQuery.data
  const canAddItems = slot.is_joined && slot.status === 'OPEN'

  return (
    <div className="space-y-6">
      <Link
        className="text-sm font-semibold text-swiggy-orange"
        href={
          slotQuery.data
            ? getCampusOutletHref(slotQuery.data.id, slotQuery.data.restaurant_id)
            : '/student/outlets'
        }
      >
        Back to {slot.restaurant_name} slot
      </Link>

      {restaurantQuery.data ? (
        <RestaurantSummaryCard
          hasActiveSlot={slot.status === 'OPEN' && slot.is_joined}
          restaurant={restaurantQuery.data}
        />
      ) : restaurantQuery.isError ? (
        <ErrorState message="Restaurant details could not be loaded." />
      ) : (
        <LoadingState label="Loading restaurant details..." />
      )}

      <section>
        <p className="text-xs font-bold uppercase tracking-[0.12em] text-swiggy-orange">
          Individual order
        </p>
        <h2 className="mt-1 text-xl font-extrabold text-swiggy-ink">
          Choose menu items
        </h2>
        <p className="mt-1 text-sm text-swiggy-muted">
          Your order and item choices remain separate from other participants.
        </p>
      </section>

      {!canAddItems ? (
        <p
          className="rounded-xl border border-swiggy-border bg-white p-4 text-sm text-swiggy-muted"
          id="slot-add-disabled-reason"
        >
          {!slot.is_joined ? (
            <>
              Join this slot before creating an order.{' '}
              <Link
                className="font-bold text-swiggy-orange underline"
                href={getCampusOutletHref(slotQuery.data.id, slotQuery.data.restaurant_id)}
              >
                Open outlet
              </Link>
            </>
          ) : (
            'This slot is closed. New orders cannot be submitted.'
          )}
        </p>
      ) : null}

      {slotQuery.data && restaurantQuery.data ? (
        <section className="rounded-2xl border border-swiggy-border bg-white p-4">
          <p className="text-xs font-bold uppercase tracking-[0.1em] text-swiggy-orange">
            Pickup preference
          </p>
          <p className="mt-2 text-sm font-extrabold text-swiggy-ink">
            {restaurantQuery.data.pickup_point_name}
          </p>
          <p className="mt-1 text-xs text-swiggy-muted">
            Slot starts {new Date(slotQuery.data.starts_at).toLocaleString()} ·{' '}
            {slotQuery.data.duration_minutes} minutes
          </p>
          <p className="mt-2 text-xs leading-5 text-swiggy-muted">
            Delivery is coordinated to this campus pickup point for everyone in the slot.
          </p>
        </section>
      ) : null}

      {menuQuery.isLoading ? (
        <LoadingState label="Loading the restaurant menu..." />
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
      ) : menuQuery.data?.length ? (
        <>
          <DishSearchInput onChange={setDishSearch} value={dishSearch} />
          <DietFilterChips context="Slot menu" />
          <div className="space-y-3" id="menu-items">
            {visibleMenuItems.length ? (
              visibleMenuItems.map((item) => {
                const quantity = cartMatchesContext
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
                      onAdd={() => setSelectedItem(item)}
                      onDecrement={() => decrementItem(item, quantity)}
                      onIncrement={() => increment(item.id)}
                      quantity={quantity}
                    />
                  </article>
                )
              })
            ) : (
              <EmptyState
                title="No dishes match your search"
                description="Try searching for a different dish."
              />
            )}
          </div>
        </>
      ) : (
        <EmptyState
          title="No menu items listed"
          description="Please check back later."
        />
      )}

      {canAddItems && suggestedItems.length ? (
        <section aria-labelledby="menu-pairings-heading" className="space-y-3">
          <div>
            <h2
              className="text-lg font-extrabold text-swiggy-ink"
              id="menu-pairings-heading"
            >
              Try with your order
            </h2>
            <p className="mt-1 text-xs text-swiggy-muted">
              More available items from this restaurant menu.
            </p>
          </div>
          <div className="-mx-4 flex gap-3 overflow-x-auto px-4 pb-2 no-scrollbar">
            {suggestedItems.map((item) => {
              const quantity = cartMatchesContext
                ? quantities[String(item.id)] ?? 0
                : 0
              return (
                <article
                  className="w-[230px] shrink-0 rounded-2xl border border-swiggy-border bg-white p-3"
                  key={item.id}
                >
                  <h3 className="truncate text-sm font-bold text-swiggy-ink">{item.name}</h3>
                  <p className="mt-1 line-clamp-2 min-h-8 text-xs text-swiggy-muted">
                    {item.description || 'Description not provided.'}
                  </p>
                  <div className="mt-3 flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-swiggy-ink">
                      {currency.format(Number(item.price))}
                    </span>
                    <AddToCartButton
                      canAdd={canAddItems}
                      disabledDescriptionId="slot-add-disabled-reason"
                      isAvailable={item.is_available}
                      itemName={item.name}
                      onAdd={() => setSelectedItem(item)}
                      onDecrement={() => decrementItem(item, quantity)}
                      onIncrement={() => increment(item.id)}
                      quantity={quantity}
                    />
                  </div>
                </article>
              )
            })}
          </div>
        </section>
      ) : null}

      <aside
        className="h-fit rounded-2xl border border-swiggy-border bg-white p-5"
        id="order-review"
      >
        <h2 className="text-lg font-bold text-swiggy-ink">Review your order</h2>
        <p className="mt-1 text-sm text-swiggy-muted">
          Final prices and fees are calculated by the server when you submit.
        </p>
        {selectedItems.length ? (
          <ul className="mt-4 divide-y divide-swiggy-border">
            {selectedItems.map(({ itemId, quantity, item }) => (
              <li className="flex items-start justify-between gap-3 py-3" key={itemId}>
                <div>
                  <p className="font-semibold text-swiggy-ink">
                    {item?.name ?? 'Menu item unavailable'}
                  </p>
                  <p className="text-sm text-swiggy-muted">
                    {quantity} × {item ? currency.format(Number(item.price)) : '—'}
                  </p>
                  {userId !== null && slot ? (
                    <p className="mt-1 text-xs text-swiggy-muted">
                      {getCartSpecialInstructions(
                        { userId, slotId: slot.id, restaurantId: slot.restaurant_id },
                        itemId,
                      ) || 'No special instructions'}
                    </p>
                  ) : null}
                </div>
                <button
                  className="text-xs font-semibold text-red-700 underline focus-visible:outline-2 focus-visible:outline-offset-2"
                  onClick={() => removeCartItem(itemId)}
                  type="button"
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-4 rounded-xl bg-swiggy-canvas p-4 text-sm text-swiggy-muted">
            Add available items to start your order.
          </p>
        )}
        {createOrderMutation.isError ? (
          <p className="mt-3 text-sm text-red-700" role="alert">
            We couldn&apos;t place this order. The slot or menu may have changed; review and try
            again.
          </p>
        ) : null}
        <button
          className="mt-5 w-full rounded-xl bg-swiggy-orange px-4 py-3 text-sm font-bold text-white transition hover:bg-[#e64a00] active:bg-[#cc4200] disabled:cursor-not-allowed disabled:opacity-50"
          disabled={!canSubmit || createOrderMutation.isPending}
          onClick={() => createOrderMutation.mutate()}
          type="button"
        >
          {createOrderMutation.isPending ? 'Submitting order...' : 'Place order'}
        </button>
      </aside>

      {restaurantQuery.data && menuQuery.data && userId !== null ? (
        <FloatingCartBar
          href="#order-review"
          menuItems={menuQuery.data}
          restaurantId={slot.restaurant_id}
          restaurantName={restaurantQuery.data.name}
          slotId={slot.id}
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
            userId !== null
              ? getCartSpecialInstructions(
                  { userId, slotId: slot.id, restaurantId: slot.restaurant_id },
                  selectedItem.id,
                )
              : ''
          }
          initialQuantity={quantities[String(selectedItem.id)] ?? 1}
          item={selectedItem}
          key={selectedItem.id}
          onAdd={(quantity, instructions) => {
            onAddItem(selectedItem, quantity, instructions)
          }}
          onClose={closeInstructions}
        />
      ) : null}
    </div>
  )
}

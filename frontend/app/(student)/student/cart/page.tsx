'use client'

import { Suspense, useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { useRouter, useSearchParams } from 'next/navigation'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Minus, Plus, ShoppingBag, Trash2 } from 'lucide-react'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
import {
  clearCartSpecialInstructions,
  getCartSpecialInstructions,
  setCartSpecialInstructions,
} from '@/components/student/cartSpecialInstructions'
import { getCampusOutletHref } from '@/components/student/campusOutletNavigation'
import {
  orderQueryKeys,
  restaurantQueryKeys,
  restaurantsApi,
  slotQueryKeys,
  slotsApi,
  ordersApi,
} from '@/services/api/client'
import { formatRemainingTime } from '@/lib/slotCountdown'
import { useAuthStore } from '@/store/useAuthStore'
import { useCartStore } from '@/store/useCartStore'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
})

function parseId(value: string | null): number | null {
  if (!value) return null
  const parsed = Number(value)
  return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : null
}

function amountToCents(value: string | null | undefined): number | null {
  if (value == null) return null
  const amount = Number(value)
  return Number.isFinite(amount) && amount >= 0 ? Math.round(amount * 100) : null
}

export default function StudentCartPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading your cart..." />}>
      <StudentCartContent />
    </Suspense>
  )
}

function StudentCartContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const slotId = parseId(searchParams.get('slotId'))
  const requestedOutletId = parseId(searchParams.get('outletId'))
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const userId = user?.id ?? null
  const campusId = user?.campus_id ?? null
  const queryClient = useQueryClient()
  const quantities = useCartStore((state) => state.quantities)
  const cartUserId = useCartStore((state) => state.userId)
  const cartSlotId = useCartStore((state) => state.slotId)
  const cartRestaurantId = useCartStore((state) => state.restaurantId)
  const increment = useCartStore((state) => state.increment)
  const decrement = useCartStore((state) => state.decrement)
  const removeItem = useCartStore((state) => state.removeItem)
  const clearCart = useCartStore((state) => state.clearCart)
  const [now, setNow] = useState<number | null>(null)
  const [specialInstructions, setSpecialInstructions] = useState<Record<string, string>>({})

  useEffect(() => {
    const intervalId = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(intervalId)
  }, [])

  const slotQuery = useQuery({
    queryKey: slotQueryKeys.detail(userId, campusId, slotId ?? 0),
    queryFn: () => slotsApi.get(accessToken ?? '', slotId ?? 0),
    enabled: Boolean(accessToken && user?.role === 'STUDENT' && campusId !== null && slotId),
  })
  const restaurantsQuery = useQuery({
    queryKey: restaurantQueryKeys.list(userId),
    queryFn: () => restaurantsApi.list(accessToken ?? ''),
    enabled: Boolean(accessToken && user?.role === 'STUDENT' && campusId !== null),
  })
  const slot = slotQuery.data
  const outletId = slot?.restaurant_id ?? requestedOutletId
  const restaurant =
    restaurantsQuery.data?.find(
      (item) =>
        item.campus_id === campusId &&
        item.id === (requestedOutletId ?? outletId),
    ) ?? null
  const selectionMismatch = Boolean(
    slot && requestedOutletId !== null && requestedOutletId !== slot.restaurant_id,
  )
  const menuQuery = useQuery({
    queryKey: restaurantQueryKeys.menu(userId, campusId, restaurant?.id ?? 0),
    queryFn: () => restaurantsApi.menu(accessToken ?? '', restaurant?.id ?? 0),
    enabled: Boolean(accessToken && user?.role === 'STUDENT' && restaurant),
  })

  const cartMatchesContext = Boolean(
    slot &&
      userId !== null &&
      cartUserId === userId &&
      cartSlotId === slot.id &&
      cartRestaurantId === slot.restaurant_id,
  )
  const cartItems = useMemo(
    () =>
      Object.entries(cartMatchesContext ? quantities : {})
        .map(([itemId, quantity]) => {
          const id = Number(itemId)
          return {
            id,
            quantity,
            item: menuQuery.data?.find((menuItem) => menuItem.id === id),
          }
        })
        .filter((line) => Number.isSafeInteger(line.id) && line.quantity > 0),
    [cartMatchesContext, menuQuery.data, quantities],
  )
  const subtotalCents = cartItems.reduce<number | null>((total, line) => {
    if (total === null || !line.item) return null
    const unitPrice = amountToCents(line.item.price)
    return unitPrice === null ? null : total + unitPrice * line.quantity
  }, 0)
  const deliveryFeeCents = amountToCents(restaurant?.base_delivery_fee)
  const estimatedTotalCents =
    subtotalCents !== null && deliveryFeeCents !== null
      ? subtotalCents + deliveryFeeCents
      : null
  const isSlotOpen = Boolean(
    slot &&
      slot.status === 'OPEN' &&
      (now === null || new Date(slot.expires_at).getTime() > now),
  )
  const isSlotActive = Boolean(isSlotOpen && slot?.is_joined)
  const canSubmit = Boolean(
    isSlotActive &&
      cartMatchesContext &&
      cartItems.length > 0 &&
      cartItems.every(
        ({ item }) =>
          item?.is_available === true && amountToCents(item.price) !== null,
      ),
  )
  const scope =
    userId !== null && slot
      ? { userId, slotId: slot.id, restaurantId: slot.restaurant_id }
      : null

  const createOrderMutation = useMutation({
    mutationFn: () => {
      if (!accessToken || !slot || !scope || !canSubmit) {
        throw new Error('An active joined slot and available cart items are required.')
      }
      return ordersApi.create(accessToken, {
        slot_id: slot.id,
        items: cartItems.map(({ id, quantity }) => ({
          menu_item_id: id,
          quantity,
          special_instructions: getCartSpecialInstructions(scope, id) || null,
        })),
      })
    },
    onSuccess: async (order) => {
      if (scope) clearCartSpecialInstructions(scope)
      clearCart()
      await queryClient.invalidateQueries({ queryKey: orderQueryKeys.all })
      router.push(`/student/orders/${order.id}`)
    },
  })

  const setItemInstructions = (itemId: number, value: string) => {
    if (!scope) return
    const key = `${scope.userId}:${scope.slotId}:${scope.restaurantId}:${itemId}`
    setSpecialInstructions((current) => ({ ...current, [key]: value }))
    setCartSpecialInstructions(scope, itemId, value)
  }

  const decreaseItem = (itemId: number, quantity: number) => {
    if (quantity <= 1 && scope) {
      setItemInstructions(itemId, '')
    }
    decrement(itemId)
  }

  const removeCartItem = (itemId: number) => {
    if (scope) setItemInstructions(itemId, '')
    removeItem(itemId)
  }

  if (!slotId) {
    return (
      <div className="space-y-4">
        <ErrorState message="This cart link is missing a valid campus slot." />
        <Link className="font-bold text-[#FE5300]" href="/student/slots">
          Browse campus slots
        </Link>
      </div>
    )
  }
  if (slotQuery.isLoading || restaurantsQuery.isLoading) {
    return <LoadingState label="Loading your campus cart..." />
  }
  if (slotQuery.isError || !slot) {
    return (
      <div className="space-y-3">
        <ErrorState message="The selected slot could not be loaded." />
        <button
          className="min-h-10 rounded-xl border border-[#E8DAD5] px-4 text-sm font-bold"
          onClick={() => void slotQuery.refetch()}
          type="button"
        >
          Retry slot
        </button>
      </div>
    )
  }
  if (selectionMismatch) {
    return (
      <div className="space-y-4">
        <ErrorState message="This outlet does not match the selected slot." />
        <Link
          className="font-bold text-[#FE5300]"
          href={getCampusOutletHref(slot.id, slot.restaurant_id)}
        >
          Return to this slot&apos;s outlet
        </Link>
      </div>
    )
  }
  if (restaurantsQuery.isError) {
    return (
      <div className="space-y-3">
        <ErrorState message="The outlet for this cart could not be loaded." />
        <button
          className="min-h-10 rounded-xl border border-[#E8DAD5] px-4 text-sm font-bold"
          onClick={() => void restaurantsQuery.refetch()}
          type="button"
        >
          Retry outlet
        </button>
      </div>
    )
  }
  if (!restaurant) {
    return (
      <div className="space-y-4">
        <EmptyState
          title="Outlet unavailable"
          description="This cart's outlet is no longer available for the selected campus."
        />
        <Link
          className="font-bold text-[#FE5300]"
          href={getCampusOutletHref(slot.id, slot.restaurant_id)}
        >
          Return to the outlet
        </Link>
      </div>
    )
  }

  const outletHref = getCampusOutletHref(slot.id, restaurant.id)

  return (
    <div className="space-y-4 pb-[calc(100px+env(safe-area-inset-bottom))]">
      <Link
        className="inline-flex min-h-9 items-center gap-2 text-sm font-bold text-[#FE5300]"
        href={outletHref}
      >
        <ArrowLeft aria-hidden="true" className="size-4" />
        Back to {restaurant.name}
      </Link>

      <header className="rounded-2xl border border-[#F2D1C4] bg-gradient-to-br from-[#FFF7F2] to-[#F5F0FF] p-4 shadow-[0_4px_14px_rgba(80,48,38,0.06)]">
        <p className="text-[11px] font-bold uppercase tracking-[0.1em] text-[#FE5300]">
          Active campus slot
        </p>
        <h1 className="mt-1 text-xl font-extrabold text-[#110500]">Your cart</h1>
        <p className="mt-1 text-sm font-semibold text-[#30231F]">{restaurant.name}</p>
        <p className="mt-1 text-xs text-[#635B56]">
          Slot #{slot.id} · Pickup at {restaurant.pickup_point_name || restaurant.campus_name}
        </p>
        <p className="mt-1 text-xs text-[#635B56]">
          {isSlotOpen ? `Closes in ${formatRemainingTime(slot.expires_at, now)}` : 'Slot is no longer open'}
        </p>
      </header>

      {!isSlotOpen ? (
        <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs leading-5 text-amber-900" role="status">
          This slot is no longer open for new orders. Your cart is unchanged; return to campus slots to choose an open slot.
        </p>
      ) : !slot.is_joined ? (
        <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs leading-5 text-amber-900" role="status">
          Join this slot before placing your individual order.
        </p>
      ) : null}

      {menuQuery.isLoading ? (
        <LoadingState label="Loading cart item prices..." />
      ) : menuQuery.isError ? (
        <div className="space-y-3 rounded-2xl border border-red-200 bg-red-50 p-4">
          <ErrorState message="Current menu prices could not be loaded." />
          <button
            className="min-h-10 rounded-xl border border-red-300 bg-white px-4 text-sm font-bold text-red-800"
            onClick={() => void menuQuery.refetch()}
            type="button"
          >
            Retry menu
          </button>
        </div>
      ) : null}

      {cartItems.length === 0 ? (
        <section className="rounded-2xl border border-[#F2D1C4] bg-white p-5 text-center shadow-[0_3px_12px_rgba(80,48,38,0.05)]">
          <div className="mx-auto grid size-12 place-items-center rounded-full bg-[#FFF1E9] text-[#FE5300]">
            <ShoppingBag aria-hidden="true" className="size-6" />
          </div>
          <h2 className="mt-3 text-base font-extrabold text-[#110500]">Your cart is empty</h2>
          <p className="mt-1 text-sm text-[#635B56]">
            Add available dishes from {restaurant.name} to continue.
          </p>
          <Link
            className="mt-4 inline-flex min-h-11 items-center justify-center rounded-xl bg-[#FE5300] px-5 text-sm font-extrabold text-white"
            href={outletHref}
          >
            Browse menu
          </Link>
        </section>
      ) : (
        <>
          <section aria-labelledby="cart-items-heading" className="space-y-3">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-base font-extrabold text-[#110500]" id="cart-items-heading">
                Items in your cart
              </h2>
              <span className="text-xs font-semibold text-[#635B56]">
                {cartItems.reduce((total, item) => total + item.quantity, 0)}{' '}
                {cartItems.reduce((total, item) => total + item.quantity, 0) === 1 ? 'item' : 'items'}
              </span>
            </div>
            {cartItems.map(({ id, quantity, item }) => {
              const unitPriceCents = item ? amountToCents(item.price) : null
              const lineTotal =
                unitPriceCents === null ? null : currency.format((unitPriceCents * quantity) / 100)
              return (
                <article
                  className="rounded-2xl border border-[#F2D1C4] bg-white p-3.5 shadow-[0_3px_12px_rgba(80,48,38,0.05)]"
                  key={id}
                >
                  <div className="flex min-w-0 items-start justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      <h3 className="truncate text-sm font-extrabold text-[#17120F]">
                        {item?.name ?? `Menu item #${id}`}
                      </h3>
                      <p className="mt-1 text-xs text-[#635B56]">
                        {unitPriceCents === null
                          ? 'Current price unavailable'
                          : currency.format(unitPriceCents / 100)}{' '}
                        each
                      </p>
                      {lineTotal ? (
                        <p className="mt-1 text-xs font-bold text-[#30231F]">{lineTotal}</p>
                      ) : null}
                    </div>
                    <div
                      aria-label={`${item?.name ?? `Menu item ${id}`} quantity`}
                      className="inline-flex shrink-0 items-center gap-1 rounded-full border border-[#FE5300] bg-[#FFF1E9] px-1.5 py-1 text-[#FE5300]"
                      role="group"
                    >
                      <button
                        aria-label={`Decrease ${item?.name ?? `item ${id}`} quantity`}
                        className="grid size-7 place-items-center rounded-full"
                        onClick={() => decreaseItem(id, quantity)}
                        type="button"
                      >
                        <Minus aria-hidden="true" className="size-3.5" />
                      </button>
                      <span aria-live="polite" className="min-w-4 text-center text-xs font-extrabold">
                        {quantity}
                      </span>
                      <button
                        aria-label={`Increase ${item?.name ?? `item ${id}`} quantity`}
                        className="grid size-7 place-items-center rounded-full"
                        disabled={!item?.is_available}
                        onClick={() => increment(id)}
                        type="button"
                      >
                        <Plus aria-hidden="true" className="size-3.5" />
                      </button>
                    </div>
                  </div>
                  {item?.is_available === false ? (
                    <p className="mt-2 text-xs font-semibold text-red-700" role="status">
                      This item is no longer available. Remove it to continue.
                    </p>
                  ) : null}
                  <label className="mt-3 block">
                    <span className="text-xs font-semibold text-[#30231F]">
                      Special instructions <span className="font-normal text-[#81736D]">· optional</span>
                    </span>
                    <textarea
                      className="mt-1.5 min-h-16 w-full resize-y rounded-xl border border-[#E8DAD5] bg-[#FFFCFA] p-2.5 text-xs text-[#17120F] outline-none placeholder:text-[#81736D] focus:border-[#FE5300] focus:ring-2 focus:ring-[#FE5300]/15"
                      maxLength={500}
                      onChange={(event) => setItemInstructions(id, event.target.value)}
                      placeholder="Add a note for this item"
                      value={
                        scope
                          ? specialInstructions[
                              `${scope.userId}:${scope.slotId}:${scope.restaurantId}:${id}`
                            ] ?? getCartSpecialInstructions(scope, id)
                          : ''
                      }
                    />
                  </label>
                  <button
                    className="mt-2 inline-flex min-h-8 items-center gap-1.5 text-xs font-bold text-red-700"
                    onClick={() => removeCartItem(id)}
                    type="button"
                  >
                    <Trash2 aria-hidden="true" className="size-3.5" />
                    Remove item
                  </button>
                </article>
              )
            })}
          </section>

          <section aria-labelledby="cart-bill-heading" className="rounded-2xl border border-[#F2D1C4] bg-white p-4 shadow-[0_3px_12px_rgba(80,48,38,0.05)]">
            <h2 className="text-base font-extrabold text-[#110500]" id="cart-bill-heading">
              Bill summary
            </h2>
            <dl className="mt-3 space-y-2.5 border-t border-[#F4D6CA] pt-3 text-sm">
              <div className="flex justify-between gap-3">
                <dt className="text-[#635B56]">Items subtotal</dt>
                <dd className="font-semibold text-[#17120F]">
                  {subtotalCents === null ? 'Unavailable' : currency.format(subtotalCents / 100)}
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-[#635B56]">Base delivery fee</dt>
                <dd className="font-semibold text-[#17120F]">
                  {deliveryFeeCents === null ? 'Unavailable' : currency.format(deliveryFeeCents / 100)}
                </dd>
              </div>
              <div className="flex justify-between gap-3 border-t border-[#F4D6CA] pt-3 text-base font-extrabold">
                <dt className="text-[#110500]">Estimated total</dt>
                <dd className="text-[#110500]">
                  {estimatedTotalCents === null
                    ? 'Unavailable'
                    : currency.format(estimatedTotalCents / 100)}
                </dd>
              </div>
            </dl>
            <p className="mt-3 text-[11px] leading-5 text-[#635B56]">
              Final taxes and fees are calculated by CampusBite when your order is placed.
            </p>
          </section>

          {createOrderMutation.isError ? (
            <p className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs leading-5 text-red-800" role="alert">
              We couldn&apos;t create the order. The slot or menu may have changed; review your cart and retry.
            </p>
          ) : null}

          <button
            className="w-full rounded-xl bg-[#FE5300] px-4 py-3.5 text-sm font-extrabold text-white shadow-[0_4px_12px_rgba(254,83,0,0.2)] transition hover:bg-[#e94c00] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FE5300] disabled:cursor-not-allowed disabled:opacity-50"
            disabled={!canSubmit || createOrderMutation.isPending || menuQuery.isLoading}
            onClick={() => createOrderMutation.mutate()}
            type="button"
          >
            {createOrderMutation.isPending ? 'Creating order…' : 'Continue to payment'}
          </button>
        </>
      )}
    </div>
  )
}

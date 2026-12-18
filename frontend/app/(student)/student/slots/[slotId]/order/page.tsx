'use client'

import Link from 'next/link'
import { useParams, useRouter } from 'next/navigation'
import { useEffect } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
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
  const increment = useCartStore((state) => state.increment)
  const decrement = useCartStore((state) => state.decrement)
  const removeItem = useCartStore((state) => state.removeItem)
  const clearCart = useCartStore((state) => state.clearCart)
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
  const menuQuery = useQuery({
    queryKey: restaurantQueryKeys.menu(userId, campusId, restaurantId ?? 0),
    queryFn: () => restaurantsApi.menu(accessToken ?? '', restaurantId ?? 0),
    enabled: Boolean(accessToken && userId !== null && campusId !== null && restaurantId),
  })

  useEffect(() => {
    if (userId !== null && slotQuery.data) {
      bindContext(userId, slotQuery.data.id, slotQuery.data.restaurant_id)
    }
  }, [bindContext, slotQuery.data, userId])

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
  const canSubmit =
    slotQuery.data?.status === 'OPEN' &&
    slotQuery.data.is_joined &&
    selectedItems.length > 0 &&
    selectedItems.every(({ item }) => item?.is_available === true)

  const createOrderMutation = useMutation({
    mutationFn: () =>
      ordersApi.create(accessToken ?? '', {
        slot_id: slotId,
        items: selectedItems.map(({ itemId, quantity }) => ({
          menu_item_id: itemId,
          quantity,
        })),
      }),
    onSuccess: async (order) => {
      clearCart()
      await queryClient.invalidateQueries({ queryKey: orderQueryKeys.all })
      router.push(`/student/orders/${order.id}`)
    },
  })

  if (!validSlotId) return <ErrorState message="This slot link is not valid." />
  if (slotQuery.isLoading) return <LoadingState label="Opening this campus slot..." />
  if (slotQuery.isError || !slotQuery.data) {
    return (
      <div className="space-y-5">
        <Link className="text-sm font-semibold text-primary" href="/student/slots">
          Back to campus slots
        </Link>
        <ErrorState message="We couldn't find this slot on your campus." />
      </div>
    )
  }

  const slot = slotQuery.data

  return (
    <div className="space-y-7">
      <Link
        className="text-sm font-semibold text-primary"
        href={`/student/slots/${slotId}`}
      >
        Back to {slot.restaurant_name} slot
      </Link>
      <section>
        <p className="text-sm font-semibold text-[#d66d35]">INDIVIDUAL ORDER</p>
        <h1 className="mt-1 text-3xl font-bold tracking-tight">
          Choose from {slot.restaurant_name}
        </h1>
        <p className="mt-2 text-sm text-muted">
          Your order and item choices remain separate from other participants.
        </p>
      </section>

      {!slot.is_joined ? (
        <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
          Join this slot before creating an order.{' '}
          <Link className="font-bold underline" href={`/student/slots/${slotId}`}>
            View slot
          </Link>
        </p>
      ) : slot.status !== 'OPEN' ? (
        <p className="rounded-xl border border-border bg-card p-4 text-sm text-muted">
          This slot is closed. New orders cannot be submitted.
        </p>
      ) : null}

      {menuQuery.isLoading ? (
        <LoadingState label="Loading the restaurant menu..." />
      ) : menuQuery.isError ? (
        <div className="space-y-4">
          <ErrorState message="We couldn't load this menu. Please try again." />
          <button
            className="rounded-full border border-border bg-card px-4 py-2 text-sm font-semibold"
            onClick={() => void menuQuery.refetch()}
            type="button"
          >
            Try again
          </button>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[1.4fr_0.8fr]">
          <section className="space-y-3">
            {menuQuery.data?.length ? menuQuery.data.map((item) => {
              const quantity = cartMatchesContext ? quantities[String(item.id)] ?? 0 : 0
              return (
                <article
                  className={`rounded-2xl border bg-card p-5 ${
                    item.is_available ? 'border-border' : 'border-border opacity-65'
                  }`}
                  key={item.id}
                >
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div>
                      <h2 className="font-bold">{item.name}</h2>
                      <p className="mt-1 text-sm text-muted">
                        {item.description || 'Description not provided.'}
                      </p>
                      <p className="mt-3 text-sm font-semibold">
                        {currency.format(Number(item.price))}
                      </p>
                      {!item.is_available ? (
                        <p className="mt-2 text-xs font-semibold text-muted">
                          Currently unavailable
                        </p>
                      ) : null}
                    </div>
                    {item.is_available && slot.is_joined && slot.status === 'OPEN' ? (
                      <div className="flex items-center gap-2">
                        <button
                          aria-label={`Decrease ${item.name} quantity`}
                          className="size-9 rounded-full border border-border font-bold disabled:opacity-40"
                          disabled={quantity === 0}
                          onClick={() => decrement(item.id)}
                          type="button"
                        >
                          −
                        </button>
                        <span aria-live="polite" className="min-w-6 text-center font-semibold">
                          {quantity}
                        </span>
                        <button
                          aria-label={`Increase ${item.name} quantity`}
                          className="size-9 rounded-full border border-border font-bold"
                          onClick={() => increment(item.id)}
                          type="button"
                        >
                          +
                        </button>
                      </div>
                    ) : null}
                  </div>
                </article>
              )
            }) : (
              <p className="rounded-2xl border border-dashed border-border bg-card p-6 text-sm text-muted">
                No menu items are listed for this restaurant.
              </p>
            )}
          </section>

          <aside className="h-fit rounded-2xl border border-border bg-card p-5 lg:sticky lg:top-24">
            <h2 className="text-lg font-bold">Review your order</h2>
            <p className="mt-1 text-sm text-muted">
              Final prices and fees are calculated by the server when you submit.
            </p>
            {selectedItems.length ? (
              <ul className="mt-4 divide-y divide-border">
                {selectedItems.map(({ itemId, quantity, item }) => (
                  <li className="flex items-start justify-between gap-3 py-3" key={itemId}>
                    <div>
                      <p className="font-semibold">{item?.name ?? 'Menu item unavailable'}</p>
                      <p className="text-sm text-muted">
                        {quantity} × {item ? currency.format(Number(item.price)) : '—'}
                      </p>
                    </div>
                    <button
                      className="text-xs font-semibold text-red-700 underline"
                      onClick={() => removeItem(itemId)}
                      type="button"
                    >
                      Remove
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-4 rounded-xl bg-background p-4 text-sm text-muted">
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
              className="mt-5 w-full rounded-lg bg-primary px-4 py-3 text-sm font-bold text-primary-foreground disabled:cursor-not-allowed disabled:opacity-50"
              disabled={!canSubmit || createOrderMutation.isPending}
              onClick={() => createOrderMutation.mutate()}
              type="button"
            >
              {createOrderMutation.isPending ? 'Submitting order...' : 'Place order'}
            </button>
          </aside>
        </div>
      )}
    </div>
  )
}

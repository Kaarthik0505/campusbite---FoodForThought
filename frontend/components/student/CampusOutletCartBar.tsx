'use client'

import Link from 'next/link'
import { ArrowRight, ShoppingCart } from 'lucide-react'
import { useMemo } from 'react'
import type { MenuItemRead, RestaurantRead, SlotRead } from '@/types/api'
import { useCartStore } from '@/store/useCartStore'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
})

type CampusOutletCartBarProps = Readonly<{
  userId: number
  restaurant: RestaurantRead
  slot: SlotRead
  menuItems: readonly MenuItemRead[]
}>

export function CampusOutletCartBar({
  userId,
  restaurant,
  slot,
  menuItems,
}: CampusOutletCartBarProps) {
  const quantities = useCartStore((state) => state.quantities)
  const cartUserId = useCartStore((state) => state.userId)
  const cartSlotId = useCartStore((state) => state.slotId)
  const cartRestaurantId = useCartStore((state) => state.restaurantId)

  const cartScopeMatches =
    cartUserId === userId &&
    cartSlotId === slot.id &&
    cartRestaurantId === restaurant.id
  const totals = useMemo(() => {
    const lines = Object.entries(cartScopeMatches ? quantities : {}).map(
      ([itemId, quantity]) => ({
        item: menuItems.find((menuItem) => menuItem.id === Number(itemId)),
        quantity,
      }),
    )
    return {
      count: lines.reduce((total, line) => total + line.quantity, 0),
      subtotal: lines.reduce(
        (total, line) =>
          total +
          (line.item && Number.isFinite(Number(line.item.price))
            ? Number(line.item.price) * line.quantity
            : 0),
        0,
      ),
      isSubtotalComplete: lines.every(
        (line) =>
          line.item !== undefined && Number.isFinite(Number(line.item.price)),
      ),
    }
  }, [cartScopeMatches, menuItems, quantities])

  if (!cartScopeMatches || totals.count === 0) return null

  return (
    <Link
      aria-label={`View cart, ${totals.count} ${
        totals.count === 1 ? 'item' : 'items'
      }, ${
        totals.isSubtotalComplete
          ? currency.format(totals.subtotal)
          : 'subtotal unavailable'
      }`}
      className="fixed bottom-[calc(82px+env(safe-area-inset-bottom))] left-1/2 z-50 flex min-h-11 w-[calc(100%-32px)] max-w-[390px] -translate-x-1/2 items-center justify-between gap-3 rounded-full bg-[#FE5300] px-4 py-2 text-white shadow-[0_6px_18px_rgba(254,83,0,0.3)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FE5300]"
      href={`/student/cart?slotId=${slot.id}&outletId=${restaurant.id}`}
    >
      <span className="flex min-w-0 items-center gap-2 text-xs font-bold">
        <ShoppingCart aria-hidden="true" className="size-4 shrink-0" />
        <span className="truncate">
          {restaurant.name} · {totals.count} {totals.count === 1 ? 'item' : 'items'} ·{' '}
          {totals.isSubtotalComplete ? currency.format(totals.subtotal) : 'Subtotal unavailable'}
        </span>
      </span>
      <span className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap text-xs font-extrabold">
        View cart <ArrowRight aria-hidden="true" className="size-4" />
      </span>
    </Link>
  )
}

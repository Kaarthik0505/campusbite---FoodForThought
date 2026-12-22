'use client'

import Link from 'next/link'
import { ArrowRight } from 'lucide-react'
import { useMemo } from 'react'
import type { MenuItemRead } from '@/types/api'
import { useCartStore } from '@/store/useCartStore'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
})

type FloatingCartBarProps = Readonly<{
  userId: number
  slotId: number
  restaurantId: number
  restaurantName: string
  menuItems: MenuItemRead[]
}>

export function FloatingCartBar({
  userId,
  slotId,
  restaurantId,
  restaurantName,
  menuItems,
}: FloatingCartBarProps) {
  const quantities = useCartStore((state) => state.quantities)
  const cartUserId = useCartStore((state) => state.userId)
  const cartSlotId = useCartStore((state) => state.slotId)
  const cartRestaurantId = useCartStore((state) => state.restaurantId)

  const matchesScope =
    cartUserId === userId &&
    cartSlotId === slotId &&
    cartRestaurantId === restaurantId
  const cartLines = useMemo(
    () =>
      Object.entries(matchesScope ? quantities : {}).map(([itemId, quantity]) => ({
        item: menuItems.find((menuItem) => menuItem.id === Number(itemId)),
        quantity,
      })),
    [matchesScope, menuItems, quantities],
  )
  const totalItems = cartLines.reduce((total, line) => total + line.quantity, 0)
  const subtotal = cartLines.reduce(
    (total, line) =>
      total + (line.item ? Number(line.item.price) * line.quantity : 0),
    0,
  )
  const hasCompleteSubtotal = cartLines.every((line) => line.item)

  if (!matchesScope || totalItems === 0) return null

  return (
    <aside
      aria-label="Shopping cart"
      className="fixed bottom-[calc(78px+env(safe-area-inset-bottom))] left-1/2 z-50 w-[calc(100%-32px)] max-w-[398px] -translate-x-1/2 rounded-2xl border border-swiggy-border bg-white p-3 shadow-floating-cart"
    >
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-extrabold text-swiggy-ink">
            {restaurantName}
          </p>
          <p className="mt-0.5 text-xs font-medium text-swiggy-muted">
            {totalItems} {totalItems === 1 ? 'item' : 'items'} ·{' '}
            {hasCompleteSubtotal ? currency.format(subtotal) : 'Subtotal unavailable'}
          </p>
        </div>
        <Link
          className="inline-flex shrink-0 items-center gap-2 rounded-xl bg-swiggy-orange px-4 py-3 text-sm font-extrabold text-white transition hover:bg-[#e64a00] active:bg-[#cc4200] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
          href={`/student/cart?slotId=${slotId}&outletId=${restaurantId}`}
        >
          View cart
          <ArrowRight aria-hidden="true" className="size-4" />
        </Link>
      </div>
    </aside>
  )
}

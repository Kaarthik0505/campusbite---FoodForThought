import { MapPin, Utensils } from 'lucide-react'
import type { RestaurantRead } from '@/types/api'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
})

export function RestaurantSummaryCard({
  restaurant,
  hasActiveSlot,
}: Readonly<{ restaurant: RestaurantRead; hasActiveSlot: boolean }>) {
  return (
    <section className="rounded-2xl border border-swiggy-border bg-white p-4 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="truncate text-xl font-extrabold text-swiggy-ink">
            {restaurant.name}
          </h1>
          <p className="mt-1 text-sm font-medium text-swiggy-muted">
            {restaurant.cuisine_type}
          </p>
        </div>
        {hasActiveSlot ? (
          <span className="shrink-0 rounded-full bg-swiggy-orange-soft px-2.5 py-1.5 text-xs font-bold text-swiggy-orange">
            Active slot
          </span>
        ) : null}
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-swiggy-canvas px-3 py-1.5 text-xs font-semibold text-swiggy-ink">
          <Utensils aria-hidden="true" className="size-3.5" />
          {restaurant.available_menu_item_count} menu items
        </span>
        <span className="rounded-full bg-swiggy-canvas px-3 py-1.5 text-xs font-semibold text-swiggy-ink">
          Base delivery fee · {currency.format(Number(restaurant.base_delivery_fee))}
        </span>
      </div>

      <p className="mt-3 flex items-center gap-2 text-sm font-medium text-swiggy-muted">
        <MapPin aria-hidden="true" className="size-4 shrink-0 text-swiggy-orange" />
        <span className="truncate">Campus pickup · {restaurant.pickup_point_name}</span>
      </p>
    </section>
  )
}

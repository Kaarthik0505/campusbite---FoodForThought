import Image from 'next/image'
import Link from 'next/link'
import { MapPin, Utensils } from 'lucide-react'
import type { RestaurantRead } from '@/types/api'

export function restaurantImageForCuisine(cuisineType: string): string {
  return cuisineType.toLocaleLowerCase().includes('asian')
    ? '/images/southside-bowl.svg'
    : '/images/campus-kitchen.svg'
}

export function RestaurantCard({
  restaurant,
  hasOpenSlot = false,
}: {
  restaurant: RestaurantRead
  hasOpenSlot?: boolean
}) {
  return (
    <Link
      className="group flex w-full gap-3 rounded-2xl border border-swiggy-border bg-white p-3 shadow-sm transition hover:border-swiggy-orange/30 hover:shadow-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
      href={`/student/restaurants/${restaurant.id}`}
    >
      <div className="relative h-[132px] w-[118px] shrink-0 overflow-hidden rounded-2xl bg-swiggy-store-bg">
        <Image
          alt={`${restaurant.cuisine_type} food illustration`}
          className="object-cover transition duration-500 group-hover:scale-105"
          fill
          sizes="118px"
          src={restaurantImageForCuisine(restaurant.cuisine_type)}
        />
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-gradient-to-t from-black/90 via-black/40 to-transparent"
        />
        <div className="absolute inset-x-2 bottom-2 text-white">
          <p className="text-xs font-extrabold leading-tight">
            ₹{restaurant.base_delivery_fee}
          </p>
          <p className="mt-0.5 text-[10px] font-medium leading-tight text-white/85">
            Base delivery fee
          </p>
        </div>
      </div>

      <div className="flex min-w-0 flex-1 flex-col py-0.5">
        <div className="flex min-w-0 items-start justify-between gap-2">
          <h3 className="min-w-0 truncate text-[16px] font-bold text-swiggy-ink">
            {restaurant.name}
          </h3>
          {hasOpenSlot ? (
            <span className="shrink-0 rounded-full bg-swiggy-orange-soft px-2 py-1 text-[10px] font-bold leading-none text-swiggy-orange">
              Open slot
            </span>
          ) : null}
        </div>

        <p className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-swiggy-green-dark">
          <Utensils aria-hidden="true" className="size-3.5" />
          {restaurant.available_menu_item_count} menu items
        </p>

        <div className="mt-2 flex min-w-0 items-center gap-1.5">
          <span className="max-w-full truncate rounded-full bg-swiggy-canvas px-2 py-1 text-[10px] font-semibold text-swiggy-muted">
            {restaurant.cuisine_type}
          </span>
        </div>

        <p className="mt-auto flex min-w-0 items-center gap-1.5 pt-2 text-xs font-medium text-swiggy-muted">
          <MapPin aria-hidden="true" className="size-3.5 shrink-0 text-swiggy-orange" />
          <span className="truncate">{restaurant.pickup_point_name}</span>
        </p>
      </div>
    </Link>
  )
}

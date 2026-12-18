import Image from 'next/image'
import Link from 'next/link'
import { ArrowUpRight, MapPin, Utensils } from 'lucide-react'
import type { RestaurantRead } from '@/types/api'

export function restaurantImageForCuisine(cuisineType: string): string {
  return cuisineType.toLocaleLowerCase().includes('asian')
    ? '/images/southside-bowl.svg'
    : '/images/campus-kitchen.svg'
}

export function RestaurantCard({ restaurant }: { restaurant: RestaurantRead }) {
  return (
    <Link
      className="group overflow-hidden rounded-3xl border border-[#e7e1d5] bg-card shadow-sm transition duration-200 hover:-translate-y-1 hover:shadow-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
      href={`/student/restaurants/${restaurant.id}`}
    >
      <div className="relative h-52 overflow-hidden bg-[#f5ead7]">
        <Image
          alt={`${restaurant.cuisine_type} food illustration`}
          className="object-cover transition duration-500 group-hover:scale-105"
          fill
          sizes="(max-width: 640px) 100vw, (max-width: 1280px) 50vw, 33vw"
          src={restaurantImageForCuisine(restaurant.cuisine_type)}
        />
        <span className="absolute left-4 top-4 rounded-full bg-white/90 px-3 py-1.5 text-xs font-bold text-[#23483c] shadow-sm">
          {restaurant.cuisine_type}
        </span>
      </div>
      <div className="p-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="text-lg font-bold tracking-tight group-hover:text-primary">
              {restaurant.name}
            </h3>
            <p className="mt-1 text-sm leading-5 text-muted">{restaurant.description}</p>
          </div>
          <span className="grid size-9 shrink-0 place-items-center rounded-full bg-[#f8f2e8] text-[#c46736] transition group-hover:bg-[#c46736] group-hover:text-white">
            <ArrowUpRight aria-hidden="true" className="size-4" />
          </span>
        </div>
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4 text-xs font-medium text-muted">
          <span className="inline-flex items-center gap-1.5">
            <MapPin aria-hidden="true" className="size-3.5 text-[#c46736]" />
            {restaurant.pickup_point_name}
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#edf4ee] px-2.5 py-1.5 text-[#285c45]">
            <Utensils aria-hidden="true" className="size-3.5" />
            {restaurant.available_menu_item_count} available
          </span>
        </div>
      </div>
    </Link>
  )
}

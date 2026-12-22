import Image from 'next/image'
import { MapPin, Star } from 'lucide-react'
import { restaurantImageForCuisine } from '@/components/student/RestaurantCard'
import type { ShowcaseRestaurant } from '@/components/student/showcaseDemoData'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
})

function formatReviewCount(count: number): string {
  return count >= 1000 ? `${(count / 1000).toFixed(1)}k+` : `${count}+`
}

export function ShowcaseRestaurantCard({
  restaurant,
}: Readonly<{ restaurant: ShowcaseRestaurant }>) {
  return (
    <article className="flex min-w-0 gap-2.5 bg-white py-3">
      <div className="relative h-[88px] w-[112px] shrink-0 overflow-hidden rounded-2xl bg-swiggy-canvas">
        <Image
          alt=""
          className="object-cover"
          fill
          sizes="112px"
          src={restaurantImageForCuisine(restaurant.cuisine)}
        />
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-transparent"
        />
        <span className="absolute inset-x-1.5 bottom-1.5 truncate text-center text-[9px] font-extrabold text-white">
          SAMPLE · FEE {currency.format(restaurant.deliveryFee)}
        </span>
      </div>
      <div className="flex min-w-0 flex-1 flex-col justify-center">
        <div className="flex min-w-0 items-center gap-1.5">
          <div className="min-w-0 flex-1">
            <h3 className="truncate text-[15px] font-extrabold leading-tight text-[#02060C]">
              {restaurant.name}
            </h3>
            <p className="mt-1 truncate text-xs leading-4 text-[#686B78]">
              {restaurant.prepMinutes}-{restaurant.prepMinutes + 5} mins ·{' '}
              {restaurant.cuisine}, {restaurant.category}
            </p>
          </div>
          <span className="inline-flex shrink-0 items-center gap-0.5 rounded-md bg-[#1BA672] px-1.5 py-1 text-[9px] font-bold leading-none text-white">
            <Star aria-hidden="true" className="size-2.5 fill-white" />
            {restaurant.rating.toFixed(1)} ({formatReviewCount(restaurant.reviewCount)})
          </span>
        </div>
        <div className="mt-2 flex min-w-0 items-center gap-1.5">
          <p className="flex min-w-0 flex-1 items-center gap-1 truncate text-xs text-[#686B78]">
            <MapPin aria-hidden="true" className="size-3 shrink-0 text-[#FF5200]" />
            <span className="truncate">Campus pickup · {restaurant.neighborhood}</span>
          </p>
          <button
            aria-label="Demo listing cannot be added to a real order"
            className="h-7 shrink-0 cursor-not-allowed rounded-md border border-[#1BA672] bg-white px-2.5 text-[10px] font-extrabold text-[#15805A]"
            disabled
            style={{ fontSize: '10px', fontWeight: 800 }}
            title="Demo listing only. Browse CampusBite to place a real order."
            type="button"
          >
            ADD
          </button>
        </div>
      </div>
    </article>
  )
}

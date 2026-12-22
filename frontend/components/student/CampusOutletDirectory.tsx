import Image from 'next/image'
import { ChevronRight, Store } from 'lucide-react'
import type { RestaurantRead } from '@/types/api'
import { getRestaurantImageUrl } from '@/components/student/campusOutletMedia'

type CampusOutletDirectoryProps = Readonly<{
  restaurants: readonly RestaurantRead[]
  selectedRestaurantId: number | null
  onSelect: (restaurantId: number) => void
}>

export function CampusOutletDirectory({
  restaurants,
  selectedRestaurantId,
  onSelect,
}: CampusOutletDirectoryProps) {
  return (
    <section aria-labelledby="campus-outlets-heading" className="space-y-2.5">
      <h2 className="text-base font-extrabold text-[#110500]" id="campus-outlets-heading">
        Campus outlets
      </h2>
      {restaurants.length ? (
        <div className="space-y-2">
          {restaurants.map((restaurant) => {
            const imageUrl = getRestaurantImageUrl(restaurant)
            const selected = restaurant.id === selectedRestaurantId
            return (
              <button
                aria-pressed={selected}
                className={`flex min-h-[72px] w-full min-w-0 items-center gap-3 rounded-[16px] border p-2.5 text-left transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF5200] ${
                  selected
                    ? 'border-[#FF8A5E] bg-[#FFF7F2]'
                    : 'border-[#F2D1C4] bg-white'
                }`}
                key={restaurant.id}
                onClick={() => onSelect(restaurant.id)}
                type="button"
              >
                <span
                  aria-label={imageUrl ? `${restaurant.name} outlet photo` : undefined}
                  className="relative grid size-12 shrink-0 place-items-center overflow-hidden rounded-xl bg-[#FFF0E8] text-[#A88779]"
                  role={imageUrl ? 'img' : undefined}
                >
                  {imageUrl ? (
                    <Image
                      alt=""
                      className="object-cover"
                      fill
                      sizes="48px"
                      src={imageUrl}
                      unoptimized
                    />
                  ) : (
                    <Store aria-hidden="true" className="size-5" />
                  )}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-bold text-[#17120F]">
                    {restaurant.name}
                  </span>
                  <span className="mt-0.5 block truncate text-[11px] text-[#635B56]">
                    {restaurant.cuisine_type}
                    {restaurant.pickup_point_name ? ` · ${restaurant.pickup_point_name}` : ''}
                  </span>
                </span>
                <ChevronRight aria-hidden="true" className="size-4 shrink-0 text-[#FF5200]" />
              </button>
            )
          })}
        </div>
      ) : (
        <p className="rounded-xl border border-dashed border-[#E8DAD5] bg-white p-4 text-sm text-[#6B5149]">
          No campus outlets match your search.
        </p>
      )}
    </section>
  )
}

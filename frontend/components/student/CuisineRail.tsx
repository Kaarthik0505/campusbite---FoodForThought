'use client'

import Image from 'next/image'
import { UtensilsCrossed } from 'lucide-react'
import { restaurantImageForCuisine } from '@/components/student/RestaurantCard'

type CuisineRailProps = Readonly<{
  cuisines: string[]
  selectedCuisine: string
  onSelectCuisine: (cuisine: string) => void
}>

export function CuisineRail({
  cuisines,
  selectedCuisine,
  onSelectCuisine,
}: CuisineRailProps) {
  const options = ['All', ...cuisines]

  return (
    <section aria-labelledby="student-cuisine-heading" className="space-y-3">
      <h2
        className="text-lg font-extrabold tracking-tight text-swiggy-ink"
        id="student-cuisine-heading"
      >
        What&apos;s on your mind?
      </h2>
      <div className="-mx-4 overflow-x-auto px-4 pb-1 no-scrollbar">
        <div aria-label="Browse by cuisine" className="flex w-max gap-4" role="group">
          {options.map((cuisine) => {
            const selected = selectedCuisine === cuisine
            return (
              <button
                aria-pressed={selected}
                className="flex w-[68px] shrink-0 flex-col items-center gap-2 text-center"
                key={cuisine}
                onClick={() => onSelectCuisine(cuisine)}
                type="button"
              >
                <span
                  className={`relative grid size-[62px] place-items-center overflow-hidden rounded-full bg-swiggy-store-bg transition ${
                    selected ? 'ring-2 ring-swiggy-orange ring-offset-2' : ''
                  }`}
                >
                  {cuisine === 'All' ? (
                    <UtensilsCrossed
                      aria-hidden="true"
                      className="size-6 text-swiggy-orange"
                    />
                  ) : (
                    <Image
                      alt=""
                      className="object-cover"
                      fill
                      sizes="62px"
                      src={restaurantImageForCuisine(cuisine)}
                    />
                  )}
                </span>
                <span
                  className={`max-w-full truncate text-xs ${
                    selected ? 'font-bold text-swiggy-orange' : 'font-medium text-swiggy-ink'
                  }`}
                >
                  {cuisine}
                </span>
              </button>
            )
          })}
        </div>
      </div>
    </section>
  )
}

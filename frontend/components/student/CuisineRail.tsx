'use client'

import Image from 'next/image'
import { useState } from 'react'
import { foodCategoryImages } from '@/components/student/foodImageCatalog'

type CuisineRailProps = Readonly<{
  selectedCategory: string
  onSelectCategory: (category: string) => void
}>

const categories = [
  { id: 'idli', label: 'Idli', filter: 'South Indian', image: foodCategoryImages.idli },
  {
    id: 'fried-rice',
    label: 'Fried Rice',
    filter: 'Rice bowls',
    image: foodCategoryImages['fried-rice'],
  },
  { id: 'burger', label: 'Burger', filter: 'Burgers', image: foodCategoryImages.burger },
  { id: 'biryani', label: 'Biryani', filter: 'Indian', image: foodCategoryImages.biryani },
  { id: 'dosa', label: 'Dosa', filter: 'Dosa', image: foodCategoryImages.dosa },
  { id: 'noodles', label: 'Noodles', filter: 'Noodles', image: foodCategoryImages.noodles },
  { id: 'samosa', label: 'Samosa', filter: 'Indian', image: foodCategoryImages.samosa },
  { id: 'coffee', label: 'Coffee', filter: 'Coffee', image: foodCategoryImages.coffee },
  { id: 'pizza', label: 'Pizza', filter: 'Pizza', image: foodCategoryImages.pizza },
]

const fallbackImage = '/food-images/menu/vegetable-rice-bowl.png'

function CategoryImage({
  src,
  alt,
  selected,
}: Readonly<{ src: string; alt: string; selected: boolean }>) {
  const [failed, setFailed] = useState(false)

  return (
    <span
      className={`relative grid aspect-square size-[60px] place-items-center overflow-hidden rounded-full border border-[#E5E7EB] bg-white shadow-[0_2px_8px_rgba(2,6,12,0.12)] ring-1 ring-black/[0.03] ${
        selected ? 'ring-2 ring-[#FF5200] ring-offset-2' : ''
      }`}
    >
      <Image
        alt={alt}
        className="object-cover"
        data-testid="food-category-image"
        fill
        onError={() => setFailed(true)}
        quality={90}
        sizes="60px"
        src={failed ? fallbackImage : src}
      />
    </span>
  )
}

export function CuisineRail({
  selectedCategory,
  onSelectCategory,
}: CuisineRailProps) {
  return (
    <section aria-labelledby="student-cuisine-heading" className="space-y-3">
      <h2
        className="text-lg font-extrabold tracking-tight text-swiggy-ink"
        id="student-cuisine-heading"
      >
        What&apos;s on your mind?
      </h2>
      <div className="-mx-4 overflow-x-auto overscroll-x-contain px-4 pb-1 scroll-px-4 no-scrollbar">
        <div
          aria-label="Browse food categories"
          className="flex w-max gap-3.5 pr-4"
          role="group"
        >
          {categories.map((category) => {
            const selected = selectedCategory === category.filter
            return (
              <button
                aria-pressed={selected}
                className="flex w-[62px] shrink-0 flex-col items-center gap-1.5 text-center"
                data-category-id={category.id}
                key={category.label}
                onClick={() => onSelectCategory(category.filter)}
                type="button"
              >
                <CategoryImage
                  alt={`${category.label} category photo`}
                  selected={selected}
                  src={category.image}
                />
                <span
                  className={`max-w-full truncate text-[11px] ${
                    selected
                      ? 'font-bold text-[#FF5200]'
                      : 'font-medium text-[#02060C]'
                  }`}
                >
                  {category.label}
                </span>
              </button>
            )
          })}
        </div>
      </div>
    </section>
  )
}

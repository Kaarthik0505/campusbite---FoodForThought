'use client'

import {
  ArrowUpDown,
  Filter,
  Leaf,
  Star,
  Zap,
} from 'lucide-react'

type HomeFilterBarProps = Readonly<{
  openSlotsOnly: boolean
  lowFeeFirst: boolean
  fastDeliveryOnly: boolean
  vegetarianOnly: boolean
  ratingsOnly: boolean
  onToggleFilter: () => void
  onToggleSort: () => void
  onToggleFastDelivery: () => void
  onToggleVegetarian: () => void
  onToggleRatings: () => void
}>

const basePillClass =
  'inline-flex min-h-9 shrink-0 items-center gap-1.5 rounded-full border border-[#D1D5DB] bg-white px-3 text-xs font-semibold text-[#02060C] transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF5200]'

export function HomeFilterBar({
  openSlotsOnly,
  lowFeeFirst,
  fastDeliveryOnly,
  vegetarianOnly,
  ratingsOnly,
  onToggleFilter,
  onToggleSort,
  onToggleFastDelivery,
  onToggleVegetarian,
  onToggleRatings,
}: HomeFilterBarProps) {
  const activeClass = 'border-[#FF5200] bg-[#FFEFE8] text-[#FF5200]'

  return (
    <div className="-mx-4 overflow-x-auto bg-white px-4 py-1 no-scrollbar">
      <div aria-label="Restaurant filters" className="flex w-max gap-2" role="group">
        <button
          aria-label="Filter demo restaurants with open slots"
          aria-pressed={openSlotsOnly}
          className={`${basePillClass} ${openSlotsOnly ? activeClass : ''}`}
          onClick={onToggleFilter}
          style={{ fontSize: '12px', fontWeight: 600 }}
          type="button"
        >
          <Filter aria-hidden="true" className="size-3.5" />
          Filter
        </button>
        <button
          aria-label="Sort demo restaurants by lowest delivery fee"
          aria-pressed={lowFeeFirst}
          className={`${basePillClass} ${lowFeeFirst ? activeClass : ''}`}
          onClick={onToggleSort}
          style={{ fontSize: '12px', fontWeight: 600 }}
          type="button"
        >
          <ArrowUpDown aria-hidden="true" className="size-3.5" />
          Sort by
        </button>
        <button
          aria-pressed={fastDeliveryOnly}
          className={`${basePillClass} ${fastDeliveryOnly ? activeClass : ''}`}
          onClick={onToggleFastDelivery}
          style={{ fontSize: '12px', fontWeight: 600 }}
          type="button"
        >
          <Zap aria-hidden="true" className="size-3.5" />
          Fast Delivery
        </button>
        <button
          aria-pressed={vegetarianOnly}
          className={`${basePillClass} ${vegetarianOnly ? activeClass : ''}`}
          onClick={onToggleVegetarian}
          style={{ fontSize: '12px', fontWeight: 600 }}
          type="button"
        >
          <Leaf aria-hidden="true" className="size-3.5 text-[#1BA672]" />
          Pure Veg
        </button>
        <button
          aria-label="Offers are unavailable because CampusBite has no promotional discounts"
          className={`${basePillClass} cursor-not-allowed text-[#9CA3AF]`}
          disabled
          title="CampusBite does not offer promotional discounts."
          style={{ fontSize: '12px', fontWeight: 600 }}
          type="button"
        >
          Offers
        </button>
        <button
          aria-pressed={ratingsOnly}
          className={`${basePillClass} ${ratingsOnly ? activeClass : ''}`}
          onClick={onToggleRatings}
          style={{ fontSize: '12px', fontWeight: 600 }}
          type="button"
        >
          <Star aria-hidden="true" className="size-3.5" />
          Ratings 4.0+
        </button>
      </div>
    </div>
  )
}

'use client'

type HomeFilterBarProps = Readonly<{
  cuisines: string[]
  selectedCuisine: string
  openSlotsOnly: boolean
  lowFeeFirst: boolean
  onSelectAll: () => void
  onToggleOpenSlots: () => void
  onToggleLowFee: () => void
  onSelectCuisine: (cuisine: string) => void
}>

const basePillClass =
  'shrink-0 rounded-full border border-swiggy-border bg-white px-3.5 py-1.5 text-xs font-semibold transition'

export function HomeFilterBar({
  cuisines,
  selectedCuisine,
  openSlotsOnly,
  lowFeeFirst,
  onSelectAll,
  onToggleOpenSlots,
  onToggleLowFee,
  onSelectCuisine,
}: HomeFilterBarProps) {
  const allSelected =
    selectedCuisine === 'All' && !openSlotsOnly && !lowFeeFirst

  return (
    <div className="sticky top-[60px] z-20 -mx-4 overflow-x-auto border-y border-swiggy-border bg-white/95 px-4 py-2 backdrop-blur no-scrollbar">
      <div aria-label="Filter restaurants" className="flex w-max gap-2" role="group">
        <button
          aria-pressed={allSelected}
          className={`${basePillClass} ${
            allSelected
              ? 'border-swiggy-orange bg-swiggy-orange-soft text-swiggy-orange'
              : 'text-swiggy-ink'
          }`}
          onClick={onSelectAll}
          type="button"
        >
          All
        </button>
        <button
          aria-pressed={openSlotsOnly}
          className={`${basePillClass} ${
            openSlotsOnly
              ? 'border-swiggy-orange bg-swiggy-orange-soft text-swiggy-orange'
              : 'text-swiggy-ink'
          }`}
          onClick={onToggleOpenSlots}
          type="button"
        >
          Open Slots
        </button>
        <button
          aria-pressed={lowFeeFirst}
          className={`${basePillClass} ${
            lowFeeFirst
              ? 'border-swiggy-orange bg-swiggy-orange-soft text-swiggy-orange'
              : 'text-swiggy-ink'
          }`}
          onClick={onToggleLowFee}
          type="button"
        >
          Low Fee
        </button>
        {cuisines.map((cuisine) => {
          const selected = selectedCuisine === cuisine
          return (
            <button
              aria-pressed={selected}
              className={`${basePillClass} ${
                selected
                  ? 'border-swiggy-orange bg-swiggy-orange-soft text-swiggy-orange'
                  : 'text-swiggy-ink'
              }`}
              key={cuisine}
              onClick={() => onSelectCuisine(cuisine)}
              type="button"
            >
              {cuisine}
            </button>
          )
        })}
      </div>
    </div>
  )
}

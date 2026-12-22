'use client'

type CuisineRailProps = Readonly<{
  selectedCategory: string
  onSelectCategory: (category: string) => void
}>

const categories = [
  { label: 'Idli', filter: 'South Indian', emoji: '🥣' },
  { label: 'Fried Rice', filter: 'Rice bowls', emoji: '🍚' },
  { label: 'Burger', filter: 'Burgers', emoji: '🍔' },
  { label: 'Biryani', filter: 'Indian', emoji: '🍛' },
  { label: 'Dosa', filter: 'Dosa', emoji: '🫓' },
  { label: 'Noodles', filter: 'Noodles', emoji: '🍜' },
  { label: 'Samosa', filter: 'Indian', emoji: '🥟' },
  { label: 'Coffee', filter: 'Coffee', emoji: '☕' },
  { label: 'Pizza', filter: 'Pizza', emoji: '🍕' },
]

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
      <div className="-mx-4 overflow-x-auto px-4 pb-1 no-scrollbar">
        <div aria-label="Browse food categories" className="flex w-max gap-3.5" role="group">
          {categories.map((category) => {
            const selected = selectedCategory === category.filter
            return (
              <button
                aria-pressed={selected}
                className="flex w-[62px] shrink-0 flex-col items-center gap-1.5 text-center"
                key={category.label}
                onClick={() => onSelectCategory(category.filter)}
                type="button"
              >
                <span
                  className={`grid size-[60px] place-items-center rounded-full border border-[#E5E7EB] bg-white text-[31px] shadow-[0_2px_8px_rgba(2,6,12,0.12)] transition ${
                    selected ? 'ring-2 ring-[#FF5200] ring-offset-2' : ''
                  }`}
                >
                  <span aria-hidden="true">{category.emoji}</span>
                </span>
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

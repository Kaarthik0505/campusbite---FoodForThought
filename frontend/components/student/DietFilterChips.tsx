'use client'

type DietFilterChipsProps = Readonly<{
  context: string
}>

export function DietFilterChips({ context }: DietFilterChipsProps) {
  return (
    <div aria-label={`${context} dietary filters`} className="flex gap-2" role="group">
      <button
        aria-describedby="diet-filter-note"
        className="inline-flex min-h-9 items-center gap-2 rounded-full border border-swiggy-border bg-swiggy-canvas px-3 text-xs font-semibold text-swiggy-muted"
        disabled
        type="button"
      >
        <span aria-hidden="true" className="size-2 rounded-full border border-swiggy-green" />
        Veg only
      </button>
      <p className="sr-only" id="diet-filter-note">
        Dietary attributes are not provided by the live menu API, so this filter is unavailable.
      </p>
    </div>
  )
}

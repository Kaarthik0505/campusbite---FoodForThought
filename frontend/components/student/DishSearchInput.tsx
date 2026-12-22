'use client'

import { Search } from 'lucide-react'

export function DishSearchInput({
  value,
  onChange,
}: Readonly<{ value: string; onChange: (value: string) => void }>) {
  return (
    <label className="flex h-11 items-center gap-3 rounded-xl bg-swiggy-canvas px-3.5 text-swiggy-muted">
      <Search aria-hidden="true" className="size-4 shrink-0" />
      <span className="sr-only">Search for dishes</span>
      <input
        className="min-w-0 flex-1 bg-transparent text-sm text-swiggy-ink outline-none placeholder:text-swiggy-muted focus-visible:ring-2 focus-visible:ring-swiggy-orange"
        onChange={(event) => onChange(event.target.value)}
        placeholder="Search for dishes"
        type="search"
        value={value}
      />
    </label>
  )
}

'use client'

import { useEffect, useState } from 'react'
import { Mic, Search } from 'lucide-react'

const searchPrompts = [
  "Search 'Main Canteen'",
  "Search 'Biryani'",
  "Search 'Campus Kitchen'",
]

export function SearchRow({
  value,
  onChange,
}: Readonly<{ value: string; onChange: (value: string) => void }>) {
  const [promptIndex, setPromptIndex] = useState(0)

  useEffect(() => {
    const intervalId = window.setInterval(() => {
      setPromptIndex((index) => (index + 1) % searchPrompts.length)
    }, 2800)

    return () => window.clearInterval(intervalId)
  }, [])

  return (
    <label className="flex h-12 w-full items-center gap-3 rounded-[12px] bg-[#F4F5F7] px-3.5 text-swiggy-muted">
      <Search aria-hidden="true" className="size-5 shrink-0" />
      <input
        aria-label="Search restaurants or cuisines"
        className="min-w-0 flex-1 bg-transparent text-sm font-medium text-swiggy-ink outline-none placeholder:text-swiggy-muted"
        onChange={(event) => onChange(event.target.value)}
        placeholder={searchPrompts[promptIndex]}
        type="search"
        value={value}
      />
      <Mic aria-hidden="true" className="size-5 shrink-0 text-swiggy-orange" />
    </label>
  )
}

'use client'

import { useEffect, useState } from 'react'
import { Mic, Search } from 'lucide-react'

const searchPhrases = [
  'Something light to eat',
  'Masala dosa & filter coffee',
  'Quick biryani before class',
  'Crispy noodles or momos',
  'Evening snacks & samosa',
  'North Indian thali',
  'Cold coffee & wraps',
]

export function SearchRow({
  value,
  onChange,
  vegetarianOnly,
  onToggleVegetarian,
}: Readonly<{
  value: string
  onChange: (value: string) => void
  vegetarianOnly: boolean
  onToggleVegetarian: () => void
}>) {
  const [promptIndex, setPromptIndex] = useState(0)
  const [isFocused, setIsFocused] = useState(false)
  const shouldRotate = !isFocused && value.length === 0

  useEffect(() => {
    if (!shouldRotate) return

    const intervalId = window.setInterval(() => {
      setPromptIndex((current) => (current + 1) % searchPhrases.length)
    }, 2900)

    return () => window.clearInterval(intervalId)
  }, [shouldRotate])

  return (
    <div className="flex h-[54px] min-w-0 items-center gap-2">
      <label className="flex h-full min-w-0 flex-1 items-center gap-3 rounded-[14px] bg-white px-3.5 text-[#686B78] shadow-sm">
        <Search aria-hidden="true" className="size-5 shrink-0" />
        <span className="relative min-w-0 flex-1">
          {!isFocused && value.length === 0 ? (
            <span
              aria-hidden="true"
              className="pointer-events-none absolute left-0 top-1/2 h-5 w-full -translate-y-1/2 overflow-hidden text-xs text-[#686B78]"
            >
              <span
                className="block transition-transform duration-300 ease-in-out motion-reduce:transition-none"
                style={{ transform: `translateY(-${promptIndex * 20}px)` }}
              >
                {searchPhrases.map((phrase, index) => (
                  <span
                    className="block h-5 whitespace-nowrap leading-5 transition-opacity duration-300 motion-reduce:transition-none"
                    key={phrase}
                    style={{ opacity: index === promptIndex ? 1 : 0 }}
                  >
                    Search for &apos;{phrase}&apos;
                  </span>
                ))}
              </span>
            </span>
          ) : null}
          <input
            aria-label="Search demo restaurants, cuisines, or food categories"
            className="relative z-10 w-full min-w-0 bg-transparent text-xs font-medium text-[#02060C] outline-none placeholder:text-transparent"
            onBlur={() => setIsFocused(false)}
            onChange={(event) => onChange(event.target.value)}
            onFocus={() => setIsFocused(true)}
            placeholder={`Search for '${searchPhrases[promptIndex]}'`}
            style={{ fontSize: '12px', fontWeight: 500 }}
            type="search"
            value={value}
          />
        </span>
        <span aria-hidden="true" className="h-6 w-px shrink-0 bg-[#E5E7EB]" />
        <Mic aria-hidden="true" className="size-5 shrink-0 text-[#FF5200]" />
      </label>
      <button
        aria-label="Show vegetarian demo restaurants"
        aria-pressed={vegetarianOnly}
        className="flex h-full w-[58px] shrink-0 flex-col items-center justify-center gap-1 rounded-[14px] bg-white text-[11px] font-extrabold text-[#686B78] shadow-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF5200]"
        onClick={onToggleVegetarian}
        style={{ fontSize: '11px', fontWeight: 800 }}
        type="button"
      >
        <span>VEG</span>
        <span
          aria-hidden="true"
          className={`relative h-3.5 w-8 rounded-full transition ${
            vegetarianOnly ? 'bg-[#1BA672]' : 'bg-[#E5E7EB]'
          }`}
        >
          <span
            className={`absolute top-0.5 size-2.5 rounded-full bg-[#1BA672] transition ${
              vegetarianOnly ? 'left-[18px] bg-white' : 'left-0.5'
            }`}
          />
        </span>
      </button>
    </div>
  )
}

'use client'

import Link from 'next/link'
import {
  ChevronRight,
  GraduationCap,
  MapPin,
  Menu,
  Mic,
  Search,
  Utensils,
} from 'lucide-react'

type CampusBiteHeaderProps = Readonly<{
  search: string
  onSearchChange: (value: string) => void
  vegetarianOnly: boolean
  onToggleVegetarian: () => void
}>

export function CampusBiteHeader({
  search,
  onSearchChange,
  vegetarianOnly,
  onToggleVegetarian,
}: CampusBiteHeaderProps) {
  return (
    <header
      className="relative isolate overflow-hidden bg-[#050505] text-white"
      style={{
        backgroundImage: "url('/images/campusbite-bg.png')",
        backgroundPosition: 'top center',
        backgroundRepeat: 'no-repeat',
        backgroundSize: '100% auto',
      }}
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-[112px] h-[172px] bg-[#092111]"
      />
      <div className="relative z-10 px-4 pb-12 pt-8">
        <div className="flex min-h-[56px] items-center justify-between gap-3">
          <div className="min-w-0">
            <Link
              className="inline-flex items-center gap-1 text-[17px] font-extrabold tracking-tight text-white"
              href="/student/campusbite"
            >
              SVCE Campus
              <ChevronRight aria-hidden="true" className="size-4 text-white/70" />
            </Link>
            <p className="mt-0.5 truncate text-xs font-medium text-white/80">
              Main Canteen &amp; Pickup Point, Mugalivakkam, Chennai
            </p>
          </div>
          <Link
            aria-label="Open account menu"
            className="relative grid size-11 shrink-0 place-items-center rounded-full border border-white/25 bg-black/50 text-white shadow-[0_0_16px_rgba(255,106,0,0.28)] transition hover:bg-black/70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
            href="/student/profile"
          >
            <Menu aria-hidden="true" className="size-5" />
            <span
              aria-hidden="true"
              className="absolute -right-0.5 -top-0.5 size-3 rounded-full border-2 border-[#050505] bg-[#16A34A]"
            />
          </Link>
        </div>

        <nav
          aria-label="Student food sections"
          className="-mx-1 mt-4 flex items-end gap-2"
        >
          <Link
            className="flex h-[56px] w-[calc(50%-4px)] shrink-0 items-center justify-center gap-2 rounded-t-[22px] border border-white/20 bg-black/55 text-sm font-bold text-white/75 transition hover:bg-white/10"
            href="/student/home"
          >
            <span aria-hidden="true" className="text-xl">
              🍔
            </span>
            Food
          </Link>
          <Link
            aria-current="page"
            className="relative flex h-[64px] w-[calc(50%-4px)] shrink-0 items-center justify-center gap-2 rounded-t-[22px] border border-[#FF6A00] border-b-0 bg-[#163820] text-sm font-extrabold text-white shadow-[0_-4px_18px_rgba(255,106,0,0.22)]"
            href="/student/campusbite"
          >
            <span aria-hidden="true" className="relative flex items-center">
              <GraduationCap className="size-6" strokeWidth={2.2} />
              <span className="absolute -bottom-2 -right-2 grid size-5 place-items-center">
                <MapPin className="absolute size-5 fill-[#FF5200] text-[#FF5200]" />
                <Utensils className="relative size-2.5 text-white" />
              </span>
            </span>
            CampusBite
          </Link>
        </nav>

        <div className="mt-4 flex h-[54px] min-w-0 items-center gap-2">
          <label className="flex h-full min-w-0 flex-1 items-center gap-3 rounded-[14px] bg-white px-3.5 text-[#5A6072] shadow-[0_4px_20px_rgba(0,0,0,0.16)]">
            <Search aria-hidden="true" className="size-5 shrink-0" />
            <input
              aria-label="Search slots, campus outlets, or dishes"
              className="min-w-0 flex-1 bg-transparent text-xs font-medium text-[#0A0B0E] outline-none placeholder:text-[#5A6072]"
              onChange={(event) => onSearchChange(event.target.value)}
              placeholder="Search slots, campus outlets, or dishes..."
              style={{ fontSize: '12px', fontWeight: 500 }}
              type="search"
              value={search}
            />
            <span aria-hidden="true" className="h-6 w-px shrink-0 bg-[#E5E7EB]" />
            <Mic aria-hidden="true" className="size-5 shrink-0 text-[#FF5200]" />
          </label>
          <button
            aria-label="Show vegetarian campus outlets"
            aria-pressed={vegetarianOnly}
            className="flex h-full w-[58px] shrink-0 flex-col items-center justify-center gap-1 rounded-[14px] bg-white text-[11px] font-extrabold text-[#5A6072] shadow-[0_4px_20px_rgba(0,0,0,0.16)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF5200]"
            onClick={onToggleVegetarian}
            style={{ fontSize: '11px', fontWeight: 800 }}
            type="button"
          >
            <span>VEG</span>
            <span
              aria-hidden="true"
              className={`relative h-3.5 w-8 rounded-full ${
                vegetarianOnly ? 'bg-[#16A34A]' : 'bg-[#E5E7EB]'
              }`}
            >
              <span
                className={`absolute top-0.5 size-2.5 rounded-full transition ${
                  vegetarianOnly ? 'left-[18px] bg-white' : 'left-0.5 bg-[#16A34A]'
                }`}
              />
            </span>
          </button>
        </div>
      </div>
    </header>
  )
}

'use client'

import Link from 'next/link'
import { ChevronRight, GraduationCap, MapPin, Menu, Utensils } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { healthQuery } from '@/services/api/client'
import { SearchRow } from '@/components/student/SearchRow'

type StudentHomeHeaderProps = Readonly<{
  search: string
  onSearchChange: (value: string) => void
  vegetarianOnly: boolean
  onToggleVegetarian: () => void
}>

export function StudentHomeHeader({
  search,
  onSearchChange,
  vegetarianOnly,
  onToggleVegetarian,
}: StudentHomeHeaderProps) {
  const health = useQuery({
    queryKey: ['backend', 'health'],
    queryFn: healthQuery,
    refetchInterval: 15_000,
    retry: 1,
  })
  const backendOnline =
    health.data?.status === 'ok' && health.data.database === 'ok'

  return (
    <header className="bg-[#092111] px-4 pb-4 pt-4 text-white">
      <div className="flex min-h-[56px] items-center justify-between gap-3">
        <div className="min-w-0">
          <Link
            className="inline-flex items-center gap-1 text-[17px] font-extrabold tracking-tight"
            href="/student/campusbite"
          >
            SVCE Campus
            <ChevronRight aria-hidden="true" className="size-4 text-white/65" />
          </Link>
          <p className="mt-0.5 truncate text-xs font-medium text-white/75">
            Main Canteen &amp; Pickup Point, Mugalivakkam, Chennai
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-3">
          <span
            aria-label={backendOnline ? 'Backend online' : 'Backend unavailable'}
            className={`size-2 rounded-full ${backendOnline ? 'bg-[#1BA672]' : 'bg-white/35'}`}
            role="status"
            title={backendOnline ? 'Backend online' : 'Backend unavailable'}
          />
          <Link
            aria-label="Open account menu"
            className="grid size-10 place-items-center rounded-full border border-white/20 bg-white/10 text-white transition hover:bg-white/15 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
            href="/student/profile"
          >
            <Menu aria-hidden="true" className="size-5" />
          </Link>
        </div>
      </div>

      <nav aria-label="Student food sections" className="-mx-1 mt-4 flex items-end gap-2">
        <Link
          aria-current="page"
          className="relative flex h-[88px] w-[112px] shrink-0 flex-col items-center justify-end gap-1.5 rounded-t-[22px] border border-b-0 border-white/70 bg-[#163820] pb-2.5 text-sm font-bold text-white shadow-[inset_0_2px_0_rgba(255,255,255,0.22)]"
          href="/student/home"
        >
          <span aria-hidden="true" className="text-[30px] leading-none">
            🍔
          </span>
          Food
        </Link>
        <Link
          className="flex h-[80px] w-[124px] shrink-0 flex-col items-center justify-end gap-1.5 rounded-t-[22px] border border-white/10 bg-white/[0.07] pb-2.5 text-sm font-semibold text-white/80 transition hover:bg-white/10"
          href="/student/campusbite"
        >
          <span aria-hidden="true" className="relative flex items-center">
            <GraduationCap className="size-7" strokeWidth={2.2} />
            <span className="absolute -bottom-2 -right-2 grid size-5 place-items-center">
              <MapPin className="absolute size-5 fill-[#FF5200] text-[#FF5200]" />
              <Utensils className="relative size-2.5 text-white" />
            </span>
          </span>
          CampusBite
        </Link>
      </nav>

      <div className="mt-4">
        <SearchRow
          onChange={onSearchChange}
          onToggleVegetarian={onToggleVegetarian}
          value={search}
          vegetarianOnly={vegetarianOnly}
        />
      </div>
    </header>
  )
}

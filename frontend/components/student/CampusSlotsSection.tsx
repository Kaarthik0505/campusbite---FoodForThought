import Link from 'next/link'
import Image from 'next/image'
import { ArrowRight, Plus } from 'lucide-react'
import type { SlotRead } from '@/types/api'
import { CampusSlotCard, CampusSlotSkeleton } from '@/components/student/CampusSlotCard'

type CampusSlotsSectionProps = Readonly<{
  slots: readonly SlotRead[]
  isLoading: boolean
  hasError: boolean
  onRetry: () => void
}>

export function CampusSlotsSection({
  slots,
  isLoading,
  hasError,
  onRetry,
}: CampusSlotsSectionProps) {
  return (
    <section aria-labelledby="active-campus-slots-heading" className="space-y-3">
      <h1
        className="text-[22px] font-extrabold tracking-tight text-[#0A0B0E]"
        id="active-campus-slots-heading"
      >
        Active Campus Slots
      </h1>

      {isLoading ? (
        <div
          aria-label="Loading active campus slots"
          className="space-y-3"
          role="status"
        >
          <CampusSlotSkeleton />
          <CampusSlotSkeleton />
        </div>
      ) : hasError ? (
        <div
          className="flex min-h-14 items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-3 py-2"
          role="alert"
        >
          <span className="min-w-0 text-xs font-medium text-red-800">
            Campus slots could not load.
          </span>
          <button
            className="min-h-9 shrink-0 rounded-lg border border-red-300 bg-white px-3 text-xs font-bold text-red-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-600"
            onClick={onRetry}
            type="button"
          >
            Retry
          </button>
        </div>
      ) : slots.length ? (
        <div className="space-y-3">
          {slots.map((slot) => (
            <CampusSlotCard key={slot.id} slot={slot} />
          ))}
        </div>
      ) : null}

      <Link
        className="relative isolate flex min-h-[82px] items-center justify-between gap-3 overflow-hidden rounded-[22px] border-2 border-[#FF6A00] bg-gradient-to-r from-[#FF5500] via-[#D34000] to-[#250900] px-4 py-3 shadow-[0_0_18px_rgba(255,85,0,0.3)] transition hover:shadow-[0_0_24px_rgba(255,85,0,0.45)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A00]"
        href="/student/slots"
      >
        <Image
          alt=""
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-0 size-full object-cover"
          fill
          sizes="(max-width: 430px) calc(100vw - 32px), 398px"
          src="/images/slot-bg.png"
          unoptimized
        />
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-0 bg-gradient-to-r from-[#FF5500]/35 via-[#D34000]/20 to-[#250900]/25"
        />
        <span className="relative z-10 min-w-0">
          <span className="block truncate text-[17px] font-extrabold text-white">
            + Create New Slot
          </span>
          <span className="mt-1 block truncate text-xs text-white/85">
            Start a group order batch for any campus outlet
          </span>
        </span>
        <span className="relative z-10 inline-flex min-h-10 shrink-0 items-center gap-1 rounded-full border border-white/20 bg-[#6B1FB8] px-3.5 text-xs font-bold text-white shadow-[0_4px_12px_rgba(44,0,73,0.25)]">
          <Plus aria-hidden="true" className="size-4" />
          Create
          <ArrowRight aria-hidden="true" className="size-3.5" />
        </span>
      </Link>
    </section>
  )
}

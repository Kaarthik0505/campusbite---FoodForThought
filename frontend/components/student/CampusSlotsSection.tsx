import Link from 'next/link'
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
        className="flex min-h-[82px] items-center justify-between gap-3 rounded-[22px] border border-[#DED5F4] bg-[#F8F7FC] px-4 py-3 shadow-[0_3px_12px_rgba(54,29,100,0.08)] transition hover:border-[#6B1FB8]/40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#6B1FB8]"
        href="/student/slots"
      >
        <span className="min-w-0">
          <span className="block truncate text-[17px] font-extrabold text-[#0A0B0E]">
            + Create New Slot
          </span>
          <span className="mt-1 block truncate text-xs text-[#5A6072]">
            Start a group order batch for any campus outlet
          </span>
        </span>
        <span className="inline-flex min-h-10 shrink-0 items-center gap-1 rounded-full bg-[#6B1FB8] px-3.5 text-xs font-bold text-white">
          <Plus aria-hidden="true" className="size-4" />
          Create
          <ArrowRight aria-hidden="true" className="size-3.5" />
        </span>
      </Link>
    </section>
  )
}

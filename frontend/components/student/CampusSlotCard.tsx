import Link from 'next/link'
import { ArrowRight, Clock3, Users } from 'lucide-react'
import type { SlotRead } from '@/types/api'

function formatSlotTime(value: string): string {
  return new Intl.DateTimeFormat('en-IN', {
    hour: 'numeric',
    minute: '2-digit',
  }).format(new Date(value))
}

export function CampusSlotCard({ slot }: Readonly<{ slot: SlotRead }>) {
  return (
    <Link
      className="flex min-h-[112px] min-w-0 items-center justify-between gap-2 rounded-[22px] border border-[#DED5F4] bg-[#F8F7FC] p-3.5 shadow-[0_3px_12px_rgba(54,29,100,0.10)] transition hover:border-[#6B1FB8]/40 hover:shadow-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#6B1FB8]"
      href={`/student/slots/${slot.id}`}
    >
      <span className="flex min-w-0 items-start gap-2">
        <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-[#F0E7FB] text-[#6B1FB8]">
          <Clock3 aria-hidden="true" className="size-4.5" />
        </span>
        <span className="min-w-0">
          <span className="block truncate text-[16px] font-extrabold text-[#0A0B0E]">
            {slot.restaurant_name}
          </span>
          <span className="mt-1 block truncate text-[11px] text-[#5A6072]">
            Slot ID: {slot.id} · Cutoff {formatSlotTime(slot.expires_at)}
          </span>
          <span className="mt-1 flex items-center gap-1 text-[11px] font-semibold text-[#16A34A]">
            <Users aria-hidden="true" className="size-3.5" />
            {slot.participant_count} Joined
          </span>
        </span>
      </span>
      <span className="flex shrink-0 flex-col items-end gap-2">
        <span className="rounded-full bg-[#E8F7EF] px-2 py-1 text-[10px] font-bold capitalize text-[#15803D]">
          {slot.status.toLocaleLowerCase()}
        </span>
        <span className="inline-flex min-h-9 items-center gap-1 rounded-full bg-[#6B1FB8] px-3 text-[11px] font-bold text-white shadow-[0_4px_12px_rgba(107,31,184,0.18)]">
          {slot.is_joined ? 'Open Slot' : 'Join Slot'}
          <ArrowRight aria-hidden="true" className="size-3.5" />
        </span>
      </span>
    </Link>
  )
}

export function CampusSlotSkeleton() {
  return (
    <div
      aria-hidden="true"
      className="flex min-h-[112px] items-center justify-between gap-3 rounded-[22px] border border-[#DED5F4] bg-[#F8F7FC] p-3.5"
    >
      <div className="flex min-w-0 flex-1 items-start gap-2">
        <div className="mt-0.5 size-8 shrink-0 animate-pulse rounded-full bg-[#E9E1F7]" />
        <div className="min-w-0 flex-1 space-y-2 pt-1">
          <div className="h-4 w-3/4 animate-pulse rounded bg-[#E9E1F7]" />
          <div className="h-3 w-full animate-pulse rounded bg-[#EEEAF4]" />
          <div className="h-3 w-1/3 animate-pulse rounded bg-[#E8F7EF]" />
        </div>
      </div>
      <div className="h-9 w-24 shrink-0 animate-pulse rounded-full bg-[#E9E1F7]" />
    </div>
  )
}

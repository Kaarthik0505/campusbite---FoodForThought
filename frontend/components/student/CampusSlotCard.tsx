import Image from 'next/image'
import Link from 'next/link'
import { ArrowRight, Clock3, User } from 'lucide-react'
import type { SlotRead } from '@/types/api'
import { getCampusOutletHref } from '@/components/student/campusOutletNavigation'

function formatSlotTime(value: string): string {
  return new Intl.DateTimeFormat('en-IN', {
    hour: 'numeric',
    minute: '2-digit',
  })
    .format(new Date(value))
    .replace(/\b(am|pm)\b/i, (period) => period.toLowerCase())
}

type CampusSlotCardProps = Readonly<{
  slot: SlotRead
  isJoining: boolean
  onJoin: (slotId: number) => void
}>

export function CampusSlotCard({
  slot,
  isJoining,
  onJoin,
}: CampusSlotCardProps) {
  const cutoff = formatSlotTime(slot.expires_at)

  return (
    <article
      className="campusbite-transition-slot-card relative isolate flex min-h-[136px] min-w-0 overflow-hidden rounded-[24px] border-2 border-[#F6D6C9] bg-[#FFF9F4] p-3 shadow-[0_4px_18px_rgba(91,49,116,0.10)]"
      data-slot-id={slot.id}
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
      <Image
        alt=""
        aria-hidden="true"
        className="pointer-events-none absolute bottom-1 left-1 z-10 h-[clamp(60px,23vw,88px)] w-[clamp(88px,29vw,112px)] object-contain"
        height={768}
        src="/images/slot-logo.png"
        unoptimized
        width={1152}
      />
      <span className="relative z-20 flex min-w-0 flex-1 flex-col justify-center">
        <span className="flex items-center gap-2 text-[12px] font-semibold text-[#38224F]">
          <Clock3 aria-hidden="true" className="size-5 shrink-0" />
          <span className="truncate">Cutoff {cutoff}</span>
        </span>
        <span className="mt-1.5 flex min-w-0 items-center gap-1">
          <span className="min-w-0 flex-1 pl-[clamp(76px,24vw,100px)]">
            <span className="block truncate text-[16px] font-extrabold text-[#302047]">
              {slot.restaurant_name}
            </span>
            <span className="mt-1 flex min-w-0 items-center gap-1 text-[10px] font-medium text-[#49335F]">
              <Clock3 aria-hidden="true" className="size-3.5 shrink-0" />
              <span className="truncate">Slot ID: {slot.id} · Cutoff {cutoff}</span>
            </span>
            <span className="mt-1.5 inline-flex items-center gap-1.5 rounded-full bg-[#E3F7DB] px-3 py-1 text-[11px] font-bold text-[#14803B]">
              <span aria-hidden="true" className="size-2.5 rounded-full bg-[#16A34A]" />
              {slot.status === 'OPEN' ? 'Open' : slot.status.toLocaleLowerCase()}
            </span>
          </span>
          <span className="flex shrink-0 flex-col items-end gap-1.5">
            {slot.is_joined ? (
              <Link
                className="inline-flex min-h-8 items-center gap-1 rounded-full bg-[#783CB5] px-2.5 text-[10px] font-semibold text-white shadow-[0_4px_12px_rgba(91,49,116,0.18)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#6B1FB8]"
                href={getCampusOutletHref(slot.id, slot.restaurant_id)}
              >
                <User aria-hidden="true" className="size-3.5" />
                Order Now
                <ArrowRight aria-hidden="true" className="size-3.5" />
              </Link>
            ) : (
              <button
                className="inline-flex min-h-8 items-center gap-1 rounded-full bg-[#783CB5] px-2.5 text-[10px] font-semibold text-white shadow-[0_4px_12px_rgba(91,49,116,0.18)] transition hover:bg-[#642C9E] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#6B1FB8] disabled:cursor-not-allowed disabled:opacity-60"
                disabled={isJoining}
                onClick={() => onJoin(slot.id)}
                type="button"
              >
                <User aria-hidden="true" className="size-3.5" />
                {isJoining ? 'Joining…' : 'Join Slot'}
                <ArrowRight aria-hidden="true" className="size-3.5" />
              </button>
            )}
            <span
              aria-label={`${slot.participant_count} participants`}
              className="inline-flex min-h-8 items-center gap-2 rounded-full bg-[#783CB5] px-4 text-[13px] font-semibold text-white shadow-[0_4px_12px_rgba(91,49,116,0.18)]"
            >
              <User aria-hidden="true" className="size-5" />
              {slot.participant_count}
            </span>
          </span>
        </span>
      </span>
    </article>
  )
}

export function CampusSlotSkeleton() {
  return (
    <div
      aria-hidden="true"
      className="flex min-h-[136px] items-center justify-between gap-3 rounded-[24px] border-2 border-[#F6D6C9] bg-gradient-to-r from-[#FFF4E8] via-[#F9F1F8] to-[#EEE5FA] p-3.5"
    >
      <div className="flex min-w-0 flex-1 items-start gap-2">
        <div className="mt-0.5 size-8 shrink-0 animate-pulse rounded-full bg-[#E8DDF2]" />
        <div className="min-w-0 flex-1 space-y-2 pt-1">
          <div className="h-4 w-3/4 animate-pulse rounded bg-[#E8DDF2]" />
          <div className="h-3 w-full animate-pulse rounded bg-[#EFEAF1]" />
          <div className="h-3 w-1/3 animate-pulse rounded bg-[#E3F7DB]" />
        </div>
      </div>
      <div className="h-9 w-24 shrink-0 animate-pulse rounded-full bg-[#D9C6EA]" />
    </div>
  )
}

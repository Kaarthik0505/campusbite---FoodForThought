import Image from 'next/image'
import Link from 'next/link'
import { Clock3, Store, Users } from 'lucide-react'
import type { RestaurantRead, SlotRead } from '@/types/api'
import {
  getCampusOutletDirectoryHref,
  getCampusOutletHref,
} from '@/components/student/campusOutletNavigation'

type RestaurantWithPhoto = RestaurantRead & {
  imageUrl?: string | null
  image_url?: string | null
  photoUrl?: string | null
  photo_url?: string | null
  photo?: string | null
}

type CampusSlotListCardProps = Readonly<{
  slot: SlotRead
  outlet?: RestaurantRead
  now: number
  closed?: boolean
  isJoining?: boolean
  onJoin?: () => void
}>

function getOutletPhoto(outlet: RestaurantRead | undefined): string | undefined {
  if (!outlet) return undefined
  const media = outlet as RestaurantWithPhoto
  return [
    media.imageUrl,
    media.image_url,
    media.photoUrl,
    media.photo_url,
    media.photo,
  ].find((value) => typeof value === 'string' && value.trim().length > 0)?.trim()
}

function getOutletDetails(slot: SlotRead, outlet: RestaurantRead | undefined): string {
  return [
    outlet?.pickup_point_name || outlet?.campus_name,
    slot.cuisine_type || outlet?.cuisine_type,
  ]
    .filter((value): value is string => Boolean(value))
    .join(' · ')
}

function formatRemainingTime(expiresAt: string, now: number): string {
  if (now === 0) return 'Calculating…'
  const expiry = new Date(expiresAt).getTime()
  if (!Number.isFinite(expiry)) return 'Unavailable'
  const remainingSeconds = Math.max(0, Math.ceil((expiry - now) / 1000))
  const minutes = Math.floor(remainingSeconds / 60)
  const seconds = remainingSeconds % 60
  return `${minutes}m ${seconds.toString().padStart(2, '0')}s`
}

export function CampusSlotListCard({
  slot,
  outlet,
  now,
  closed = false,
  isJoining = false,
  onJoin,
}: CampusSlotListCardProps) {
  const isOpen = !closed && slot.status === 'OPEN'
  const photo = getOutletPhoto(outlet)
  const details = getOutletDetails(slot, outlet)
  const surface = isOpen
    ? 'border-[#FFC7B1] bg-gradient-to-br from-[#FFF7F2] via-[#FFFDFC] to-[#F5F0FF] shadow-[0_5px_16px_rgba(255,85,0,0.10)]'
    : 'border-[#E0DDE8] bg-gradient-to-br from-[#FAFAFC] via-[#F8F7FA] to-[#F0EFF6] shadow-[0_4px_14px_rgba(61,50,78,0.08)]'
  const mediaBorder = isOpen ? 'border-[#FFC7B1]' : 'border-[#D9D5E2]'

  return (
    <article
      className={`overflow-hidden rounded-[22px] border p-3 ${surface}`}
      data-slot-id={slot.id}
    >
      <div className="flex min-w-0 items-start gap-2.5">
        <div
          aria-label={photo ? `${slot.restaurant_name} outlet photo` : undefined}
          className={`relative grid size-[78px] shrink-0 place-items-center overflow-hidden rounded-[15px] border-[3px] ${mediaBorder} bg-gradient-to-br from-[#F3E2D9] to-[#E8E2EF] shadow-[0_3px_10px_rgba(91,49,116,0.12)]`}
          role={photo ? 'img' : undefined}
        >
          {photo ? (
            <Image
              alt=""
              className="object-cover"
              fill
              sizes="78px"
              src={photo}
              unoptimized
            />
          ) : (
            <Store aria-hidden="true" className="size-8 text-[#8F756D]" />
          )}
        </div>

        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <h3 className="truncate text-[16px] font-extrabold leading-5 text-[#271447]">
                {slot.restaurant_name}
              </h3>
              {details ? (
                <p className="mt-0.5 truncate text-xs text-[#5A6072]">{details}</p>
              ) : null}
            </div>
            <span
              className={`shrink-0 rounded-full px-2.5 py-1 text-[10px] font-bold ${
                isOpen
                  ? 'bg-[#FFE0D5] text-[#E9470B]'
                  : 'bg-[#E7E7EF] text-[#62677A]'
              }`}
            >
              {slot.status}
            </span>
          </div>

          <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] leading-4 text-[#5A6072]">
            <span className="inline-flex items-center gap-1">
              <Users aria-hidden="true" className="size-3.5 shrink-0" />
              {slot.participant_count}{' '}
              {slot.participant_count === 1 ? 'participant' : 'participants'}
            </span>
            <span aria-hidden="true">·</span>
            <span className="inline-flex items-center gap-1">
              <Clock3 aria-hidden="true" className="size-3.5 shrink-0" />
              {isOpen ? formatRemainingTime(slot.expires_at, now) : 'Closed'}
            </span>
            <span aria-hidden="true">·</span>
            <span>{slot.duration_minutes} min duration</span>
          </div>

          {slot.is_joined ? (
            <p className="mt-0.5 text-[11px] font-medium text-[#E9470B]">
              You joined this slot
            </p>
          ) : null}
        </div>
      </div>

      {isOpen && slot.is_joined ? (
        <Link
          className="mt-2.5 flex min-h-[35px] w-full items-center justify-center rounded-[10px] bg-[#FF5200] px-3 text-xs font-extrabold text-white transition hover:bg-[#E94B00] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF5200]"
          href={getCampusOutletHref(slot.id, slot.restaurant_id)}
        >
          Order Now
        </Link>
      ) : isOpen ? (
        <button
          className="mt-2.5 flex min-h-[35px] w-full items-center justify-center rounded-[10px] bg-[#FF5200] px-3 text-xs font-extrabold text-white transition hover:bg-[#E94B00] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF5200] disabled:cursor-not-allowed disabled:opacity-60"
          disabled={isJoining}
          onClick={onJoin}
          type="button"
        >
          {isJoining ? 'Joining…' : 'Join Slot'}
        </button>
      ) : (
        <Link
          className="mt-2.5 flex min-h-[35px] w-full items-center justify-center rounded-[10px] border border-[#D8D8E4] px-3 text-xs font-bold text-[#5A6072] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#6B1FB8]"
          href={getCampusOutletDirectoryHref(slot.restaurant_id)}
        >
          View Slot
        </Link>
      )}
    </article>
  )
}

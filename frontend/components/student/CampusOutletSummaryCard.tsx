import Image from 'next/image'
import { Clock3, MapPin, Store, Utensils, Users } from 'lucide-react'
import type { RestaurantRead, SlotRead } from '@/types/api'
import { getRestaurantImageUrl } from '@/components/student/campusOutletMedia'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
})

type CampusOutletSummaryCardProps = Readonly<{
  restaurant: RestaurantRead
  activeSlot: SlotRead | null
  menuItemCount: number
  countdown: string | null
}>

export function CampusOutletSummaryCard({
  restaurant,
  activeSlot,
  menuItemCount,
  countdown,
}: CampusOutletSummaryCardProps) {
  const imageUrl = getRestaurantImageUrl(restaurant)
  const deliveryFee = Number(restaurant.base_delivery_fee)

  return (
    <section className="rounded-[22px] border border-[#FFC8B0] bg-gradient-to-br from-[#FFF7F2] via-[#FFFDFC] to-[#F5F0FF] p-3.5 shadow-[0_6px_18px_rgba(255,85,0,0.10)]">
      <div className="flex min-w-0 items-start gap-3">
        <div
          aria-label={imageUrl ? `${restaurant.name} outlet photo` : undefined}
          className="relative grid size-[104px] shrink-0 place-items-center overflow-hidden rounded-full border-[4px] border-white bg-[#F3E2D9] shadow-[0_4px_14px_rgba(91,49,116,0.16)]"
          role={imageUrl ? 'img' : undefined}
        >
          {imageUrl ? (
            <Image
              alt=""
              className="object-cover"
              fill
              sizes="104px"
              src={imageUrl}
              unoptimized
            />
          ) : (
            <Store aria-hidden="true" className="size-10 text-[#9A786D]" />
          )}
        </div>

        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <h1 className="break-words text-[19px] font-extrabold leading-6 text-[#110500]">
                {restaurant.name}
              </h1>
              <p className="mt-0.5 truncate text-xs text-[#5A514F]">
                {restaurant.cuisine_type}
                {restaurant.pickup_point_name ? ` · ${restaurant.pickup_point_name}` : ''}
              </p>
            </div>
            {activeSlot ? (
              <span className="shrink-0 rounded-full bg-[#FF5500] px-2.5 py-1 text-[10px] font-bold text-white">
                Active slot
              </span>
            ) : null}
          </div>

          <div className="mt-2 flex flex-wrap gap-1.5">
            <span className="inline-flex items-center gap-1 rounded-full border border-[#F2C8B5] bg-white/70 px-2.5 py-1 text-[10px] font-medium text-[#30231F]">
              <Utensils aria-hidden="true" className="size-3 text-[#FF5200]" />
              {menuItemCount} {menuItemCount === 1 ? 'menu item' : 'menu items'}
            </span>
            <span className="rounded-full border border-[#F2C8B5] bg-white/70 px-2.5 py-1 text-[10px] font-medium text-[#30231F]">
              Base delivery fee ·{' '}
              {Number.isFinite(deliveryFee) ? currency.format(deliveryFee) : 'Unavailable'}
            </span>
          </div>

          <p className="mt-2 flex min-w-0 items-center gap-1.5 text-[11px] leading-4 text-[#30231F]">
            <MapPin aria-hidden="true" className="size-3.5 shrink-0 text-[#FF5200]" />
            <span className="truncate">
              {restaurant.pickup_point_name || restaurant.campus_name}
            </span>
          </p>

          {activeSlot ? (
            <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] leading-4 text-[#30231F]">
              <span className="inline-flex items-center gap-1">
                <Clock3 aria-hidden="true" className="size-3.5 text-[#FF5200]" />
                {countdown}
              </span>
              <span aria-hidden="true" className="text-[#A48E83]">·</span>
              <span className="inline-flex items-center gap-1">
                <Users aria-hidden="true" className="size-3.5 text-[#FF5200]" />
                {activeSlot.participant_count}{' '}
                {activeSlot.participant_count === 1 ? 'participant' : 'participants'}
              </span>
            </div>
          ) : null}
        </div>
      </div>

      <p className="mt-2 border-t border-[#F4D6CA] pt-2 text-[10px] leading-4 text-[#6B5149]">
        Your order and item choices remain separate from other participants.
      </p>
    </section>
  )
}

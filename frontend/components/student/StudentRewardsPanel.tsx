import Link from 'next/link'
import { ChevronRight, Coins, Sparkles } from 'lucide-react'
import { ErrorState } from '@/components/common/ErrorState'
import type { StudentRewardsRead } from '@/types/api'

type StudentRewardsPanelProps = {
  data?: StudentRewardsRead
  isError: boolean
  isLoading: boolean
  onRetry: () => void
  maxEntries?: number
  showViewAll?: boolean
}

export function StudentRewardsPanel({
  data,
  isError,
  isLoading,
  onRetry,
  maxEntries,
  showViewAll = false,
}: StudentRewardsPanelProps) {
  const entries =
    maxEntries === undefined ? data?.entries ?? [] : (data?.entries ?? []).slice(0, maxEntries)

  return (
    <section aria-labelledby="student-rewards-heading" className="space-y-2 px-4">
      <div className="flex items-center justify-between gap-3">
        <h2
          className="text-sm font-extrabold text-swiggy-ink"
          id="student-rewards-heading"
        >
          Student rewards
        </h2>
        {showViewAll ? (
          <Link
            className="inline-flex items-center gap-1 text-xs font-bold text-swiggy-orange"
            href="/student/profile/rewards"
          >
            View all
            <ChevronRight aria-hidden="true" className="size-3.5" />
          </Link>
        ) : null}
      </div>

      <div className="overflow-hidden rounded-2xl border border-[#F4D6C8] bg-gradient-to-br from-[#FFF7F2] to-white">
        {isLoading ? (
          <div
            aria-label="Loading student rewards"
            className="h-28 animate-pulse bg-swiggy-canvas"
            role="status"
          />
        ) : isError ? (
          <div className="space-y-2 p-4">
            <ErrorState message="Student rewards could not be loaded." />
            <button
              className="min-h-9 rounded-full border border-swiggy-orange px-4 text-xs font-bold text-swiggy-orange"
              onClick={onRetry}
              type="button"
            >
              Try again
            </button>
          </div>
        ) : (
          <>
            <div className="flex items-center gap-3 p-4">
              <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-white text-swiggy-orange shadow-sm">
                <Coins aria-hidden="true" className="size-5" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-xs font-semibold text-swiggy-muted">Your coin balance</p>
                <p className="mt-0.5 text-2xl font-extrabold leading-none text-swiggy-ink">
                  {data?.balance_coins.toLocaleString() ?? 0}
                  <span className="ml-1 text-sm font-bold text-swiggy-orange">coins</span>
                </p>
              </div>
              <Sparkles aria-hidden="true" className="size-5 shrink-0 text-amber-500" />
            </div>

            <div className="border-t border-[#F4D6C8] px-4 py-3">
              <p className="text-[11px] leading-4 text-swiggy-muted">
                Earn coins when a slot closes with your confirmed, paid, non-refunded order.
              </p>
              <p className="mt-1 text-[11px] leading-4 text-swiggy-muted">
                Per eligible student: 5 coins for 1-3 paid participants, 10 for 4-6, and 15 for 7+.
              </p>
              {entries.length ? (
                <ul aria-label="Recent student rewards" className="mt-3 divide-y divide-[#F4D6C8]">
                  {entries.map((entry) => (
                    <li
                      className="flex items-center justify-between gap-3 py-2 first:pt-0 last:pb-0"
                      key={entry.id}
                    >
                      <span className="min-w-0">
                        <span className="block truncate text-xs font-bold text-swiggy-ink">
                          Slot #{entry.slot_id}
                        </span>
                        <span className="block truncate text-[10px] text-swiggy-muted">
                          {entry.participant_count}{' '}
                          {entry.participant_count === 1 ? 'paid participant' : 'paid participants'}
                        </span>
                      </span>
                      <span className="shrink-0 text-xs font-extrabold text-green-700">
                        +{entry.coins} coins
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-xs font-medium text-swiggy-muted">
                  Your completed slot rewards will appear here.
                </p>
              )}
            </div>
          </>
        )}
      </div>
    </section>
  )
}

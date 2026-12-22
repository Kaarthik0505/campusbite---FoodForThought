'use client'

import Link from 'next/link'
import { ChevronLeft } from 'lucide-react'
import { StudentRewardsPanel } from '@/components/student/StudentRewardsPanel'
import { useStudentRewardsQuery } from '@/components/student/useStudentRewardsQuery'

export default function StudentRewardsPage() {
  const rewardsQuery = useStudentRewardsQuery()

  return (
    <div className="-mx-4 -mt-3 space-y-4 pb-2">
      <header className="rounded-b-[28px] bg-swiggy-orange-soft px-5 pb-5 pt-4">
        <Link
          className="inline-flex min-h-9 items-center gap-1 text-xs font-bold text-swiggy-orange"
          href="/student/profile"
        >
          <ChevronLeft aria-hidden="true" className="size-4" />
          Account
        </Link>
        <h1 className="mt-2 text-2xl font-extrabold tracking-tight text-swiggy-ink">
          Student rewards
        </h1>
        <p className="mt-1 text-sm text-swiggy-muted">
          Earn CampusBite Coins when eligible slots close.
        </p>
      </header>

      <StudentRewardsPanel
        data={rewardsQuery.data}
        isError={rewardsQuery.isError}
        isLoading={rewardsQuery.isLoading}
        onRetry={() => void rewardsQuery.refetch()}
      />
    </div>
  )
}

'use client'

import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Bell,
  ChevronRight,
  ClipboardList,
  Compass,
  Coins,
  CreditCard,
  LogOut,
  MapPin,
  ReceiptText,
  ShieldCheck,
  UtensilsCrossed,
} from 'lucide-react'
import { ErrorState } from '@/components/common/ErrorState'
import { clearUserCartSpecialInstructions } from '@/components/student/cartSpecialInstructions'
import { StudentRewardsPanel } from '@/components/student/StudentRewardsPanel'
import { useStudentRewardsQuery } from '@/components/student/useStudentRewardsQuery'
import {
  clearOrderQueries,
  clearRewardQueries,
  clearRestaurantQueries,
  clearSlotQueries,
  orderQueryKeys,
  ordersApi,
} from '@/services/api/client'
import { useAuthStore } from '@/store/useAuthStore'
import { useCartStore } from '@/store/useCartStore'

const quickLinks = [
  { label: 'My orders', href: '/student/orders', icon: ReceiptText },
  { label: 'CampusBite', href: '/student/campusbite', icon: Compass },
  { label: 'Campus slots', href: '/student/slots', icon: ClipboardList },
  { label: 'Explore food', href: '/student/home', icon: UtensilsCrossed },
]

const settingsGroups = [
  {
    title: 'Campus & payments',
    signOut: false,
    rows: [
      {
        label: 'Campus pickup point',
        description: 'Campus outlets and pickup location.',
        href: '/student/campusbite',
        icon: MapPin,
      },
      {
        label: 'Payment information',
        description: 'Payment attempts on your orders.',
        href: '/student/orders',
        icon: CreditCard,
      },
    ],
  },
  {
    title: 'Account',
    signOut: true,
    rows: [
      {
        label: 'Student rewards',
        description: 'CampusBite Coins earned when eligible slots close.',
        href: '/student/profile/rewards',
        icon: Coins,
      },
      {
        label: 'Order updates',
        description: 'Track status on order details.',
        href: undefined,
        icon: Bell,
      },
      {
        label: 'Account security',
        description: 'Protected by your student sign-in.',
        href: undefined,
        icon: ShieldCheck,
      },
    ],
  },
]

export default function StudentProfilePage() {
  const router = useRouter()
  const queryClient = useQueryClient()
  const user = useAuthStore((state) => state.user)
  const accessToken = useAuthStore((state) => state.accessToken)
  const clearSession = useAuthStore((state) => state.clearSession)
  const clearCart = useCartStore((state) => state.clearCart)
  const rewardsQuery = useStudentRewardsQuery()
  const ordersQuery = useQuery({
    queryKey: orderQueryKeys.list(user?.id ?? null),
    queryFn: () => ordersApi.list(accessToken ?? '', { limit: 3 }),
    enabled: Boolean(accessToken && user?.role === 'STUDENT'),
  })

  const signOut = () => {
    if (user) clearUserCartSpecialInstructions(user.id)
    clearRestaurantQueries(queryClient)
    clearSlotQueries(queryClient)
    clearOrderQueries(queryClient)
    clearRewardQueries(queryClient)
    clearCart()
    clearSession()
    router.replace('/login')
  }

  return (
    <div className="-mx-4 -mt-3 space-y-4 pb-2">
      <header className="rounded-b-[28px] bg-swiggy-orange-soft px-5 pb-5 pt-4">
        <p className="text-xs font-bold uppercase tracking-[0.12em] text-swiggy-orange">
          Your CampusBite
        </p>
        <h1 className="mt-2 text-2xl font-extrabold tracking-tight text-swiggy-ink">
          Hey, {user?.full_name?.split(' ')[0] || 'there'}!
        </h1>
        <p className="mt-1 truncate text-sm text-swiggy-muted">{user?.email}</p>
        <div className="mt-4 flex items-center gap-2 rounded-xl bg-white/80 px-3 py-2.5">
          <MapPin aria-hidden="true" className="size-4 shrink-0 text-swiggy-orange" />
          <span className="text-xs font-semibold text-swiggy-ink">
            Campus pickup is coordinated through your student account.
          </span>
        </div>
      </header>

      <section aria-label="Quick links" className="px-4">
        <div className="grid grid-cols-4 gap-2">
          {quickLinks.map((item) => {
            const Icon = item.icon
            return (
              <Link
                className="flex min-h-[82px] min-w-0 flex-col items-center justify-center gap-1.5 rounded-2xl border border-swiggy-border bg-white px-1.5 py-2.5 text-center focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
                href={item.href}
                key={item.label}
              >
                <span className="grid size-9 place-items-center rounded-xl bg-swiggy-canvas text-swiggy-orange">
                  <Icon aria-hidden="true" className="size-4" />
                </span>
                <span className="text-[10px] font-bold leading-tight text-swiggy-ink">
                  {item.label}
                </span>
              </Link>
            )
          })}
        </div>
      </section>

      <StudentRewardsPanel
        data={rewardsQuery.data}
        isError={rewardsQuery.isError}
        isLoading={rewardsQuery.isLoading}
        maxEntries={2}
        onRetry={() => void rewardsQuery.refetch()}
        showViewAll
      />

      {settingsGroups.map((group) => (
        <section
          aria-label={group.title}
          className="space-y-2 px-4"
          key={group.title}
        >
          <h2 className="text-sm font-extrabold text-swiggy-ink">{group.title}</h2>
          <div className="overflow-hidden rounded-2xl border border-swiggy-border bg-white">
            {group.rows.map((item) => {
              const Icon = item.icon
              const content = (
                <>
                  <Icon aria-hidden="true" className="size-4 shrink-0 text-swiggy-muted" />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-medium text-swiggy-ink">
                      {item.label}
                    </span>
                    <span className="mt-0.5 block truncate text-[10px] leading-4 text-swiggy-muted">
                      {item.description}
                    </span>
                  </span>
                  {item.href ? (
                    <ChevronRight aria-hidden="true" className="size-4 text-swiggy-muted" />
                  ) : null}
                </>
              )
              return item.href ? (
                <Link
                  className="flex min-h-11 items-center gap-3 border-b border-swiggy-border px-4 py-2.5 last:border-b-0 focus-visible:outline-2 focus-visible:outline-inset focus-visible:outline-swiggy-orange"
                  href={item.href}
                  key={item.label}
                >
                  {content}
                </Link>
              ) : (
                <div
                  className="flex min-h-11 items-center gap-3 border-b border-swiggy-border px-4 py-2.5 last:border-b-0"
                  key={item.label}
                >
                  {content}
                </div>
              )
            })}
            {group.signOut ? (
              <button
                className="flex min-h-11 w-full items-center gap-3 px-4 py-2.5 text-left text-sm font-semibold text-red-700 focus-visible:outline-2 focus-visible:outline-inset focus-visible:outline-swiggy-orange"
                onClick={signOut}
                type="button"
              >
                <LogOut aria-hidden="true" className="size-4 shrink-0" />
                Sign out
                <ChevronRight aria-hidden="true" className="ml-auto size-4" />
              </button>
            ) : null}
          </div>
        </section>
      ))}

      <section aria-labelledby="past-orders-heading" className="space-y-3 px-4">
        <div className="flex items-center justify-between gap-3">
          <h2
            className="text-lg font-extrabold text-swiggy-ink"
            id="past-orders-heading"
          >
            Past orders
          </h2>
          <span className="text-xs font-medium text-swiggy-muted">Your individual history</span>
        </div>
        {ordersQuery.isLoading ? (
          <div
            aria-label="Loading past orders"
            className="h-20 animate-pulse rounded-2xl bg-swiggy-canvas"
            role="status"
          />
        ) : ordersQuery.isError ? (
          <ErrorState message="Past orders could not be loaded." />
        ) : ordersQuery.data?.length ? (
          <div className="rounded-2xl border border-swiggy-border bg-white p-4">
            <p className="text-sm font-bold text-swiggy-ink">
              {ordersQuery.data.length} recent{' '}
              {ordersQuery.data.length === 1 ? 'order' : 'orders'}
            </p>
            <p className="mt-1 text-xs text-swiggy-muted">
              Latest status: {ordersQuery.data[0].status.replaceAll('_', ' ')}
            </p>
          </div>
        ) : (
          <div className="rounded-2xl border border-dashed border-swiggy-border bg-white px-4 py-6 text-center">
            <span className="mx-auto grid size-11 place-items-center rounded-full bg-swiggy-orange-soft text-swiggy-orange">
              <ReceiptText aria-hidden="true" className="size-5" />
            </span>
            <p className="mt-3 text-sm font-bold text-swiggy-ink">No past orders yet</p>
            <p className="mt-1 text-xs text-swiggy-muted">
              Your completed campus orders will show up here.
            </p>
          </div>
        )}
        <Link
          className="inline-flex min-h-10 items-center gap-2 rounded-full border border-swiggy-orange px-4 text-xs font-extrabold tracking-wide text-swiggy-orange focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
          href="/student/orders"
        >
          BROWSE PAST ORDERS
          <ChevronRight aria-hidden="true" className="size-3.5" />
        </Link>
      </section>

      <footer className="px-4 pb-2 text-center text-[10px] text-swiggy-muted">
        CampusBite · Student app · Version 1.0.0
      </footer>
    </div>
  )
}

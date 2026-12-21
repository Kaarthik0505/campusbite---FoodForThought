'use client'

import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  CircleUserRound,
  ListOrdered,
  Radio,
  ReceiptText,
  UtensilsCrossed,
  X,
} from 'lucide-react'
import { useState } from 'react'
import {
  clearOrderQueries,
  clearRestaurantQueries,
  clearSlotQueries,
  slotQueryKeys,
  slotsApi,
} from '@/services/api/client'
import { useAuthStore } from '@/store/useAuthStore'
import { useCartStore } from '@/store/useCartStore'

export function StudentBottomNav() {
  const pathname = usePathname()
  const router = useRouter()
  const queryClient = useQueryClient()
  const [accountOpen, setAccountOpen] = useState(false)
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const clearSession = useAuthStore((state) => state.clearSession)
  const clearCart = useCartStore((state) => state.clearCart)

  const slotsQuery = useQuery({
    queryKey: slotQueryKeys.list(user?.id ?? null, user?.campus_id ?? null),
    queryFn: () => {
      if (!accessToken) throw new Error('Sign in to view active slots.')
      return slotsApi.list(accessToken)
    },
    enabled: Boolean(accessToken && user?.role === 'STUDENT'),
  })

  const activeSlot =
    slotsQuery.data?.find(
      (slot) =>
        slot.is_joined &&
        (slot.status === 'OPEN' ||
          slot.status === 'LOCKED' ||
          slot.status === 'PROCESSING'),
    ) ??
    slotsQuery.data?.find(
      (slot) =>
        slot.status === 'OPEN' ||
        slot.status === 'LOCKED' ||
        slot.status === 'PROCESSING',
    )

  const signOut = () => {
    clearRestaurantQueries(queryClient)
    clearSlotQueries(queryClient)
    clearOrderQueries(queryClient)
    clearCart()
    clearSession()
    router.replace('/login')
  }

  const isActive = (href: string) => {
    if (href === '/student/home') return pathname === '/student/home'
    if (href === '/student/slots') return pathname === '/student/slots'
    if (href === '/student/orders') return pathname.startsWith('/student/orders')
    if (href.startsWith('/student/slots/')) {
      return pathname === href || pathname.startsWith(`${href}/`)
    }
    return pathname.startsWith(href)
  }

  const navItems = [
    {
      label: 'Food',
      href: '/student/home',
      icon: UtensilsCrossed,
    },
    {
      label: 'Slots',
      href: '/student/slots',
      icon: ListOrdered,
    },
    {
      label: 'Orders',
      href: '/student/orders',
      icon: ReceiptText,
    },
    {
      label: 'Active',
      href: activeSlot ? `/student/slots/${activeSlot.id}` : '/student/slots',
      icon: Radio,
    },
  ]

  return (
    <>
      {accountOpen ? (
        <button
          aria-label="Close account menu"
          className="fixed inset-0 z-40 bg-swiggy-ink/20"
          onClick={() => setAccountOpen(false)}
          type="button"
        />
      ) : null}

      {accountOpen ? (
        <aside
          aria-label="Account"
          className="fixed bottom-[82px] left-1/2 z-50 w-[calc(100%-32px)] max-w-[398px] -translate-x-1/2 rounded-2xl border border-swiggy-border bg-white p-4 shadow-floating-cart"
        >
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-sm font-extrabold text-swiggy-ink">
                {user?.full_name || 'Student account'}
              </p>
              <p className="mt-1 text-xs text-swiggy-muted">{user?.email}</p>
            </div>
            <button
              aria-label="Close account menu"
              className="grid size-8 place-items-center rounded-full bg-swiggy-canvas"
              onClick={() => setAccountOpen(false)}
              type="button"
            >
              <X aria-hidden="true" className="size-4" />
            </button>
          </div>
          <button
            className="mt-4 flex w-full items-center justify-center rounded-xl bg-swiggy-orange px-4 py-3 text-sm font-bold text-white"
            onClick={signOut}
            type="button"
          >
            Sign out
          </button>
        </aside>
      ) : null}

      <nav
        aria-label="Student navigation"
        className="fixed bottom-0 left-1/2 z-40 w-full max-w-[430px] -translate-x-1/2 border-t border-swiggy-border bg-white px-2 pb-[max(8px,env(safe-area-inset-bottom))] pt-2"
      >
        <div className="grid grid-cols-5">
          {navItems.map((item) => {
            const active = isActive(item.href)
            const Icon = item.icon
            return (
              <Link
                aria-current={active ? 'page' : undefined}
                className={`flex min-h-[58px] flex-col items-center justify-center gap-1 rounded-xl text-[11px] ${
                  active
                    ? 'font-bold text-swiggy-orange'
                    : 'font-medium text-swiggy-muted'
                }`}
                href={item.href}
                key={item.label}
              >
                <Icon aria-hidden="true" className="size-[20px]" strokeWidth={active ? 2.5 : 2} />
                <span>{item.label}</span>
              </Link>
            )
          })}

          <button
            aria-expanded={accountOpen}
            className={`flex min-h-[58px] flex-col items-center justify-center gap-1 rounded-xl text-[11px] ${
              accountOpen
                ? 'font-bold text-swiggy-orange'
                : 'font-medium text-swiggy-muted'
            }`}
            onClick={() => setAccountOpen((open) => !open)}
            type="button"
          >
            <CircleUserRound
              aria-hidden="true"
              className="size-[20px]"
              strokeWidth={accountOpen ? 2.5 : 2}
            />
            <span>Account</span>
          </button>
        </div>
      </nav>
    </>
  )
}

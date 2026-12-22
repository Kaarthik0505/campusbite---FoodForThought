'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { CircleUserRound, Compass, ReceiptText, UtensilsCrossed } from 'lucide-react'

const navItems = [
  { label: 'Food', href: '/student/home', icon: UtensilsCrossed },
  { label: 'CampusBite', href: '/student/campusbite', icon: Compass },
  { label: 'Orders', href: '/student/orders', icon: ReceiptText },
  { label: 'Account', href: '/student/profile', icon: CircleUserRound },
]

export function StudentBottomNav() {
  const pathname = usePathname()
  const foodMode = pathname === '/student/home'
  const visibleNavItems = foodMode
    ? navItems.filter((item) => item.href !== '/student/campusbite')
    : navItems

  const isActive = (href: string) => {
    if (href === '/student/home') return pathname === href
    return pathname === href || pathname.startsWith(`${href}/`)
  }

  return (
    <nav
      aria-label="Student navigation"
      className="fixed bottom-0 left-1/2 z-40 w-full max-w-[430px] -translate-x-1/2 border-t border-swiggy-border bg-white px-2 pb-[max(8px,env(safe-area-inset-bottom))] pt-2"
    >
      <div className={foodMode ? 'grid grid-cols-3' : 'grid grid-cols-4'}>
        {visibleNavItems.map((item) => {
          const active = isActive(item.href)
          const Icon = item.icon
          return (
            <Link
              aria-current={active ? 'page' : undefined}
              className={`flex min-h-[58px] min-w-0 flex-col items-center justify-center gap-1 rounded-xl text-[10px] ${
                active ? 'font-bold text-swiggy-orange' : 'font-medium text-swiggy-muted'
              }`}
              href={item.href}
              key={item.label}
            >
              <Icon
                aria-hidden="true"
                className="size-[20px]"
                strokeWidth={active ? 2.5 : 2}
              />
              <span className="max-w-full truncate">{item.label}</span>
            </Link>
          )
        })}
      </div>
    </nav>
  )
}

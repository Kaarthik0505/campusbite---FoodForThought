'use client'

import Link from 'next/link'
import Image from 'next/image'
import { usePathname } from 'next/navigation'
import { useEffect, useState } from 'react'
import { CalendarClock, ReceiptText, Store, UtensilsCrossed } from 'lucide-react'

const campusNavItems = [
  { label: 'CampusBite', href: '/student/campusbite', icon: UtensilsCrossed },
  { label: 'Slots', href: '/student/slots', icon: CalendarClock },
  { label: 'Outlets', href: '/student/outlets', icon: Store },
  { label: 'My Orders', href: '/student/orders', icon: ReceiptText },
]

export function CampusBiteBottomNav() {
  const pathname = usePathname()
  const [hash, setHash] = useState('')

  useEffect(() => {
    const updateHash = () => setHash(window.location.hash)
    updateHash()
    window.addEventListener('hashchange', updateHash)
    return () => window.removeEventListener('hashchange', updateHash)
  }, [])

  const isActive = (href: string) => {
    if (href === '/student/outlets') {
      return (
        pathname.startsWith('/student/restaurants/') ||
        pathname === '/student/outlets' ||
        pathname === '/student/cart' ||
        (pathname === '/student/campusbite' && hash === '#restaurants')
      )
    }
    if (href === '/student/campusbite') {
      return pathname === href && hash !== '#restaurants'
    }
    return pathname === href || pathname.startsWith(`${href}/`)
  }

  return (
    <nav
      aria-label="CampusBite navigation"
      className="fixed bottom-0 left-1/2 z-40 w-full max-w-[430px] -translate-x-1/2 border-t border-[#E5E7EB] bg-white/95 px-2 pb-[max(8px,env(safe-area-inset-bottom))] pt-2 shadow-[0_-5px_20px_rgba(10,11,14,0.06)] backdrop-blur"
    >
      <div className="grid grid-cols-4">
        {campusNavItems.map((item) => {
          const active = isActive(item.href)
          const Icon = item.icon
          return (
            <Link
              aria-current={active ? 'page' : undefined}
              className={`relative flex min-h-[58px] min-w-0 flex-col items-center justify-center gap-1 rounded-xl text-[10px] ${
                active ? 'font-bold text-[#FF5200]' : 'font-medium text-[#5A6072]'
              }`}
              href={item.href}
              key={item.label}
            >
              {item.label === 'CampusBite' ? (
                <Image
                  alt=""
                  className="size-[21px] object-contain"
                  height={21}
                  src="/images/logo.png"
                  unoptimized
                  width={21}
                />
              ) : (
                <Icon
                  aria-hidden="true"
                  className="size-[21px]"
                  strokeWidth={active ? 2.5 : 2}
                />
              )}
              <span className="max-w-full truncate">{item.label}</span>
              {active ? (
                <span
                  aria-hidden="true"
                  className="absolute bottom-0 size-1.5 rounded-full bg-[#FF5200]"
                />
              ) : null}
            </Link>
          )
        })}
      </div>
    </nav>
  )
}

'use client'

import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useQueryClient } from '@tanstack/react-query'
import { LogOut, PanelsTopLeft } from 'lucide-react'
import type { ReactNode } from 'react'
import type { Role } from '@/types/api'
import { BackendHealthBadge } from '@/components/common/BackendHealthBadge'
import { RoleGuard } from '@/components/common/RoleGuard'
import {
  clearOrderQueries,
  clearRestaurantQueries,
  clearSlotQueries,
} from '@/services/api/client'
import { useCartStore } from '@/store/useCartStore'
import { useAuthStore } from '@/store/useAuthStore'

const workspaceInfo: Record<
  Role,
  { name: string; href: string; title: string; links: { href: string; label: string }[] }
> = {
  STUDENT: {
    name: 'Student workspace',
    href: '/student/home',
    title: 'Student home',
    links: [
      { href: '/student/home', label: 'Student home' },
      { href: '/student/slots', label: 'Campus slots' },
      { href: '/student/orders', label: 'My orders' },
    ],
  },
  RESTAURANT: {
    name: 'Restaurant workspace',
    href: '/restaurant/dashboard',
    title: 'Restaurant dashboard',
    links: [
      { href: '/restaurant/dashboard', label: 'Dashboard' },
      { href: '/restaurant/batches', label: 'Batch queue' },
    ],
  },
  OPERATIONS: {
    name: 'Operations workspace',
    href: '/operations/dashboard',
    title: 'Operations dashboard',
    links: [
      { href: '/operations/dashboard', label: 'Dashboard' },
      { href: '/operations/batches', label: 'Batches' },
      { href: '/operations/deliveries', label: 'Deliveries' },
    ],
  },
}

export function WorkspaceShell({
  role,
  children,
}: Readonly<{ role: Role; children: ReactNode }>) {
  const router = useRouter()
  const queryClient = useQueryClient()
  const user = useAuthStore((state) => state.user)
  const clearSession = useAuthStore((state) => state.clearSession)
  const clearCart = useCartStore((state) => state.clearCart)
  const info = workspaceInfo[role] ?? workspaceInfo.STUDENT

  return (
    <RoleGuard role={role}>
      <div className="min-h-screen">
        <header className="sticky top-0 z-10 flex min-h-16 items-center justify-between border-b border-border bg-card px-5 lg:px-8">
          <Link className="flex items-center gap-2 font-semibold tracking-tight" href={info.href}>
            <span className="grid size-9 place-items-center rounded-xl bg-primary text-primary-foreground">
              <PanelsTopLeft aria-hidden="true" className="size-5" />
            </span>
            CampusBite
          </Link>
          <div className="flex items-center gap-4">
            <BackendHealthBadge />
            <span className="hidden text-sm text-muted sm:inline">{user?.full_name}</span>
            <button
              className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm hover:bg-background"
              onClick={() => {
                clearRestaurantQueries(queryClient)
                clearSlotQueries(queryClient)
                clearOrderQueries(queryClient)
                clearCart()
                clearSession()
                router.replace('/login')
              }}
              type="button"
            >
              <LogOut aria-hidden="true" className="size-4" />
              Sign out
            </button>
          </div>
        </header>
        <div className="mx-auto grid min-h-[calc(100vh-4rem)] max-w-7xl grid-cols-1 lg:grid-cols-[240px_1fr]">
          <aside className="border-b border-border bg-card p-5 lg:border-r lg:border-b-0">
            <p className="mb-3 text-xs font-semibold uppercase tracking-wider text-muted">
              {info.name}
            </p>
            <nav className="space-y-1">
              {info.links.map((link) => (
                <Link
                  className="block rounded-lg px-3 py-2.5 text-sm font-medium text-foreground hover:bg-background"
                  href={link.href}
                  key={link.href}
                >
                  {link.label}
                </Link>
              ))}
            </nav>
          </aside>
          <main className="p-5 sm:p-8">{children}</main>
        </div>
      </div>
    </RoleGuard>
  )
}

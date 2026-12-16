'use client'

import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { useAuthStore } from '@/store/useAuthStore'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { ApiError } from '@/services/api/client'
import { studentApi, studentQueryKeys } from '@/services/api/student'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'
import type { Role, OrderList } from '@/types/api'

export default function OrdersPage() {
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)

  const query = useQuery({
    queryKey: studentQueryKeys.myOrders,
    queryFn: () => studentApi.listMyOrders(accessToken as string),
    enabled: Boolean(accessToken),
  })

  const error = query.error
  const errorMessage =
    error instanceof ApiError && typeof error.detail === 'string'
      ? error.detail
      : error
        ? 'Unable to load orders.'
        : null

  if (errorMessage) return <ErrorState message={errorMessage} />
  if (query.isLoading || !query.data)
    return <LoadingState label="Loading orders…" />

  const orders: OrderList[] = query.data

  return (
    <WorkspaceShell role={user?.role as Role}>
      <div className="space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-sm font-medium text-primary">Student workspace</p>
            <h1 className="mt-1 text-3xl font-bold tracking-tight">My orders</h1>
            <p className="mt-2 text-sm leading-6 text-muted">
              View your individual orders and their status.
            </p>
          </div>
          <Link
            className="inline-flex items-center gap-2 rounded-lg border border-border bg-primary text-primary-foreground px-4 py-2 text-sm font-medium hover:bg-primary/90"
            href="/student/orders/new"
          >
            Place new order
          </Link>
        </div>

        <section>
          <h2 className="text-lg font-semibold">Orders</h2>
          {orders.length === 0 ? (
            <EmptyState
              title="No orders yet"
              description="Place your first order from a restaurant on your campus."
              action={
                <Link
                  className="inline-flex items-center gap-2 rounded-lg border border-border bg-primary text-primary-foreground px-4 py-2 text-sm font-medium hover:bg-primary/90"
                  href="/student/orders/new"
                >
                  Place new order
                </Link>
              }
            />
          ) : (
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {orders.map((order: OrderList) => (
                <li
                  key={order.id}
                  className="rounded-xl border border-border bg-card p-4"
                >
                  <Link className="block" href={`/student/orders/${order.id}`}>
                    <h3 className="font-semibold">Order {order.id}</h3>
                    <p className="text-sm text-muted">
                      Status: {order.status} &bull; Payment: {order.payment_status}
                    </p>
                    <p className="mt-1 text-sm font-medium">
                      Total: {order.total_amount}
                    </p>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </WorkspaceShell>
  )
}

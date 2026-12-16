'use client'

import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useAuthStore } from '@/store/useAuthStore'
import { useRouter } from 'next/navigation'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { ApiError } from '@/services/api/client'
import {
  studentApi,
  studentQueryKeys,
} from '@/services/api/student'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'
import type { Role, MenuItem, Slot } from '@/types/api'

type SelectedItem = { menuItemId: number; quantity: number }

export default function NewOrderPage() {
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const queryClient = useQueryClient()
  const router = useRouter()

  const [selectedSlotId, setSelectedSlotId] = useState<number | null>(null)
  const [selectedItems, setSelectedItems] = useState<SelectedItem[]>([])

  const slotsQuery = useQuery({
    queryKey: studentQueryKeys.slots,
    queryFn: () => studentApi.listSlots(accessToken as string),
    enabled: Boolean(accessToken),
  })

  const selectedSlot: Slot | undefined =
    slotsQuery.data?.find((s: Slot) => s.id === selectedSlotId)

  const menuQuery = useQuery({
    queryKey: studentQueryKeys.menu(selectedSlot?.restaurant_id ?? -1),
    queryFn: () =>
      studentApi.getMenu(accessToken as string, selectedSlot?.restaurant_id ?? -1),
    enabled: Boolean(accessToken) && !!selectedSlot,
  })

  const createMutation = useMutation({
    mutationFn: () =>
      studentApi.createOrder(accessToken as string, {
        slot_id: selectedSlotId!,
        items: selectedItems.map((si) => ({
          menu_item_id: si.menuItemId,
          quantity: si.quantity,
        })),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: studentQueryKeys.myOrders })
      setSelectedItems([])
      router.replace('/student/orders')
    },
  })

  const error = slotsQuery.error ?? menuQuery.error
  const errorMessage =
    error instanceof ApiError && typeof error.detail === 'string'
      ? error.detail
      : error
        ? 'Unable to load data.'
        : null

  if (errorMessage) return <ErrorState message={errorMessage} />
  if (slotsQuery.isLoading || (selectedSlot && menuQuery.isLoading))
    return <LoadingState label="Loading…" />

  const toggleItem = (menuItemId: number) => {
    setSelectedItems((prev) => {
      const existing = prev.find((i) => i.menuItemId === menuItemId)
      if (existing) {
        return existing.quantity > 1
          ? prev.map((i) =>
              i.menuItemId === menuItemId ? { ...i, quantity: i.quantity - 1 } : i
            )
          : prev.filter((i) => i.menuItemId !== menuItemId)
      }
      return [...prev, { menuItemId, quantity: 1 }]
    })
  }

  const subtotal = selectedItems.reduce(
    (sum, si) => {
      const item = menuQuery.data?.find((m: MenuItem) => m.id === si.menuItemId)
      return item ? sum + Number(item.price) * si.quantity : sum
    },
    0
  )

  return (
    <WorkspaceShell role={user?.role as Role}>
      <div className="space-y-6">
        <div>
          <p className="text-sm font-medium text-primary">Student workspace</p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight">New order</h1>
          <p className="mt-2 text-sm leading-6 text-muted">
            Select a slot and add menu items from that slot&apos;s restaurant.
          </p>
        </div>

        <section className="grid gap-6 sm:grid-cols-1 lg:grid-cols-3">
          <div className="lg:col-span-1">
            <h2 className="text-lg font-semibold">Slots</h2>
            {slotsQuery.isLoading ? (
              <LoadingState label="Loading slots…" />
            ) : slotsQuery.data?.length === 0 ? (
              <EmptyState
                title="No slots"
                description="Create or join a slot before placing an order."
              />
            ) : (
              <ul className="space-y-2">
                {(slotsQuery.data as Slot[]).map((slot: Slot) => (
                  <button
                    key={slot.id}
                    onClick={() => setSelectedSlotId(slot.id)}
                    className={`w-full text-left rounded-lg border px-3 py-2 text-sm ${
                      selectedSlotId === slot.id
                        ? 'bg-primary text-primary-foreground border-primary'
                        : 'bg-background text-foreground hover:bg-background'
                    }`}
                  >
                    <div className="font-semibold">Slot {slot.id}</div>
                    <div className="text-xs text-muted">
                      {slot.status} &bull; {slot.duration_minutes} min
                    </div>
                  </button>
                ))}
              </ul>
            )}
          </div>

          {selectedSlot && menuQuery.data ? (
            <div className="lg:col-span-2">
              <div className="flex items-end justify-between gap-2 mb-3">
                <h2 className="text-lg font-semibold">
                  Menu — {selectedSlot.restaurant_id}
                </h2>
                <span className="text-sm font-medium text-muted">
                  {selectedItems.length} item(s)
                </span>
              </div>
              {menuQuery.data.length === 0 ? (
                <EmptyState
                  title="No available items"
                  description="This slot&apos;s restaurant has no available menu items."
                />
              ) : (
                <ul className="space-y-2">
                  {(menuQuery.data as MenuItem[]).map((item: MenuItem) => {
                    const selected = selectedItems.find(
                      (si) => si.menuItemId === item.id
                    )
                    return (
                      <li
                        key={item.id}
                        className="flex items-center justify-between rounded-lg border border-border bg-card p-3"
                      >
                        <div>
                          <h3 className="font-semibold">{item.name}</h3>
                          <p className="text-xs text-muted">
                            {item.description ?? ''}
                          </p>
                          <p className="text-sm font-medium">{item.price}</p>
                        </div>
                        <div className="flex items-center gap-2">
                          <button
                            onClick={() => toggleItem(item.id)}
                            className="rounded-lg border border-border px-2 py-1 text-sm hover:bg-background"
                            disabled={!selected && selectedItems.length >= 5}
                          >
                            {selected ? '–' : '+'}
                          </button>
                          {selected && (
                            <span className="text-sm font-medium">
                              {selected.quantity}
                            </span>
                          )}
                        </div>
                      </li>
                    )
                  })}
                </ul>
              )}
            </div>
          ) : null}

          {selectedSlot && selectedItems.length > 0 ? (
            <div className="lg:col-span-1 rounded-xl border border-border bg-card p-4">
              <h3 className="font-semibold mb-2">Order summary</h3>
              <p className="text-sm text-muted">Subtotal: {subtotal.toFixed(2)}</p>
              <p className="text-xs text-muted">
                Delivery share is added by the server when the batch is finalized.
              </p>
              <button
                className="mt-4 w-full rounded-lg border border-border bg-primary text-primary-foreground px-4 py-2 text-sm font-medium hover:bg-primary/90 disabled:opacity-50 disabled:cursor-not-allowed"
                disabled={createMutation.isPending}
                onClick={() => void createMutation.mutate()}
              >
                {createMutation.isPending ? 'Placing order…' : 'Place order'}
              </button>
            </div>
          ) : null}
        </section>
      </div>
    </WorkspaceShell>
  )
}

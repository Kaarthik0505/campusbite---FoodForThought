'use client'

import { create } from 'zustand'

type CartState = {
  userId: number | null
  slotId: number | null
  restaurantId: number | null
  quantities: Record<string, number>
  bindContext: (userId: number, slotId: number, restaurantId: number) => void
  setQuantity: (menuItemId: number, quantity: number) => void
  increment: (menuItemId: number) => void
  decrement: (menuItemId: number) => void
  removeItem: (menuItemId: number) => void
  clearCart: () => void
}

export const useCartStore = create<CartState>((set) => ({
  userId: null,
  slotId: null,
  restaurantId: null,
  quantities: {},
  bindContext: (userId, slotId, restaurantId) =>
    set((state) =>
      state.userId === userId &&
      state.slotId === slotId &&
      state.restaurantId === restaurantId
        ? state
        : { userId, slotId, restaurantId, quantities: {} },
    ),
  setQuantity: (menuItemId, quantity) =>
    set((state) => {
      const quantities = { ...state.quantities }
      if (quantity <= 0) {
        delete quantities[String(menuItemId)]
      } else {
        quantities[String(menuItemId)] = Math.floor(quantity)
      }
      return { quantities }
    }),
  increment: (menuItemId) =>
    set((state) => {
      const key = String(menuItemId)
      return { quantities: { ...state.quantities, [key]: (state.quantities[key] ?? 0) + 1 } }
    }),
  decrement: (menuItemId) =>
    set((state) => {
      const key = String(menuItemId)
      const quantity = (state.quantities[key] ?? 0) - 1
      const quantities = { ...state.quantities }
      if (quantity <= 0) {
        delete quantities[key]
      } else {
        quantities[key] = quantity
      }
      return { quantities }
    }),
  removeItem: (menuItemId) =>
    set((state) => {
      const quantities = { ...state.quantities }
      delete quantities[String(menuItemId)]
      return { quantities }
    }),
  clearCart: () => set({ quantities: {} }),
}))

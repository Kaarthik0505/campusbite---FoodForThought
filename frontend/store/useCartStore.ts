'use client'

import { create } from 'zustand'

type CartState = {
  selectedMenuItemIds: number[]
  selectMenuItem: (menuItemId: number) => void
  clearSelection: () => void
}

export const useCartStore = create<CartState>((set) => ({
  selectedMenuItemIds: [],
  selectMenuItem: (menuItemId) =>
    set((state) => ({
      selectedMenuItemIds: state.selectedMenuItemIds.includes(menuItemId)
        ? state.selectedMenuItemIds
        : [...state.selectedMenuItemIds, menuItemId],
    })),
  clearSelection: () => set({ selectedMenuItemIds: [] }),
}))

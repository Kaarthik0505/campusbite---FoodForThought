'use client'

import { create } from 'zustand'
import { createJSONStorage, persist } from 'zustand/middleware'
import type { Role, UserRead } from '@/types/api'

type AuthState = {
  accessToken: string | null
  user: UserRead | null
  hydrated: boolean
  setSession: (accessToken: string, user: UserRead) => void
  clearSession: () => void
  setHydrated: (hydrated: boolean) => void
}

export const roleHome: Record<Role, string> = {
  STUDENT: '/student/home',
  RESTAURANT: '/restaurant/dashboard',
  OPERATIONS: '/operations/dashboard',
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      user: null,
      hydrated: false,
      setSession: (accessToken, user) => set({ accessToken, user }),
      clearSession: () => set({ accessToken: null, user: null }),
      setHydrated: (hydrated) => set({ hydrated }),
    }),
    {
      name: 'campusbite-auth',
      storage: createJSONStorage(() => localStorage),
      partialize: (state) => ({ accessToken: state.accessToken, user: state.user }) as AuthState,
      onRehydrateStorage: () => (state) => state?.setHydrated(true),
    },
  ),
)

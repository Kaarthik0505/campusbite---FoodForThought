'use client'

import type { ReactNode } from 'react'

export function StudentShell({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <div className="min-h-dvh bg-swiggy-canvas">
      <div className="relative mx-auto min-h-dvh max-w-[430px] bg-white shadow-sm">
        {children}
      </div>
    </div>
  )
}

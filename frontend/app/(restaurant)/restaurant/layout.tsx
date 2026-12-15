import type { ReactNode } from 'react'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'

export default function RestaurantLayout({ children }: Readonly<{ children: ReactNode }>) {
  return <WorkspaceShell role="RESTAURANT">{children}</WorkspaceShell>
}

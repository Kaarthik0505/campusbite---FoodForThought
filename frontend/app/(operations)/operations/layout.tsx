import type { ReactNode } from 'react'
import { OperationsEventsBridge } from '@/components/operations/OperationsEventsBridge'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'

export default function OperationsLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <WorkspaceShell role="OPERATIONS">
      <OperationsEventsBridge />
      {children}
    </WorkspaceShell>
  )
}

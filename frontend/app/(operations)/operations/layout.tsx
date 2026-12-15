import type { ReactNode } from 'react'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'

export default function OperationsLayout({ children }: Readonly<{ children: ReactNode }>) {
  return <WorkspaceShell role="OPERATIONS">{children}</WorkspaceShell>
}

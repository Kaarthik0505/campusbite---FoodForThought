import type { ReactNode } from 'react'
import { RoleGuard } from '@/components/common/RoleGuard'
import { StudentShell } from '@/components/student/StudentShell'
import { StudentNavigation } from '@/components/student/StudentNavigation'

export default function StudentLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <RoleGuard role="STUDENT">
      <StudentShell>
        <main className="px-4 pb-36">{children}</main>
        <StudentNavigation />
      </StudentShell>
    </RoleGuard>
  )
}

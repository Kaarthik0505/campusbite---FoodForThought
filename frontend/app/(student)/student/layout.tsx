import type { ReactNode } from 'react'
import { RoleGuard } from '@/components/common/RoleGuard'
import { StudentBottomNav } from '@/components/student/StudentBottomNav'
import { StudentShell } from '@/components/student/StudentShell'
import { StudentTopBar } from '@/components/student/StudentTopBar'

export default function StudentLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <RoleGuard role="STUDENT">
      <StudentShell>
        <StudentTopBar />
        <main className="px-4 pb-36">{children}</main>
        <StudentBottomNav />
      </StudentShell>
    </RoleGuard>
  )
}

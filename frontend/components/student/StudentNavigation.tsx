'use client'

import { usePathname } from 'next/navigation'
import { CampusBiteBottomNav } from '@/components/student/CampusBiteBottomNav'
import { StudentBottomNav } from '@/components/student/StudentBottomNav'
import { StudentTopBar } from '@/components/student/StudentTopBar'

function isCampusBiteRoute(pathname: string): boolean {
  return (
    pathname === '/student/campusbite' ||
    pathname.startsWith('/student/slots') ||
    pathname.startsWith('/student/orders') ||
    pathname.startsWith('/student/restaurants/')
  )
}

export function StudentNavigation() {
  const pathname = usePathname()
  const campusMode = isCampusBiteRoute(pathname)

  return (
    <>
      {pathname === '/student/campusbite' ? null : <StudentTopBar />}
      {campusMode ? <CampusBiteBottomNav /> : <StudentBottomNav />}
    </>
  )
}

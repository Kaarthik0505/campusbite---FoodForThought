'use client'

import { usePathname } from 'next/navigation'
import { CampusBiteBottomNav } from '@/components/student/CampusBiteBottomNav'
import { StudentBottomNav } from '@/components/student/StudentBottomNav'
import { StudentTopBar } from '@/components/student/StudentTopBar'

function isCampusBiteRoute(pathname: string): boolean {
  return (
    pathname === '/student/campusbite' ||
    pathname === '/student/outlets' ||
    pathname === '/student/cart' ||
    pathname.startsWith('/student/slots') ||
    pathname.startsWith('/student/orders') ||
    pathname.startsWith('/student/restaurants/')
  )
}

export function StudentNavigation() {
  const pathname = usePathname()
  const campusMode = isCampusBiteRoute(pathname)
  const hasCampusBitePageHeader =
    pathname === '/student/campusbite' ||
    pathname === '/student/outlets' ||
    pathname === '/student/slots'

  return (
    <>
      {hasCampusBitePageHeader ? null : <StudentTopBar />}
      {campusMode ? <CampusBiteBottomNav /> : <StudentBottomNav />}
    </>
  )
}

'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { usePathname } from 'next/navigation'
import { CampusBiteBottomNav } from '@/components/student/CampusBiteBottomNav'
import { CampusBiteTransitionOverlay } from '@/components/student/CampusBiteTransitionOverlay'
import { StudentBottomNav } from '@/components/student/StudentBottomNav'
import { StudentTopBar } from '@/components/student/StudentTopBar'

const FOOD_TO_CAMPUSBITE_TRANSITION_EVENT = 'campusbite:food-to-campus-transition'
const CAMPUSBITE_DESTINATION_READY_EVENT = 'campusbite:destination-ready'
const DESTINATION_RELEASE_DELAY_MS = 50
const DESTINATION_READY_FALLBACK_MS = 3500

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
  const transitionNonce = useRef(0)
  const activeTransitionKey = useRef<number | null>(null)
  const destinationReady = useRef(false)
  const timelineCompleteKey = useRef<number | null>(null)
  const releaseTimer = useRef<number | null>(null)
  const fallbackTimer = useRef<number | null>(null)
  const [transitionKey, setTransitionKey] = useState<number | null>(null)
  const [waitingForDestination, setWaitingForDestination] = useState(false)
  const campusMode = isCampusBiteRoute(pathname)
  const hasAccountPageHeader =
    pathname === '/student/profile' || pathname.startsWith('/student/profile/')
  const hideSharedStudentTopBar = campusMode || hasAccountPageHeader

  const releaseTransition = useCallback((completedKey: number) => {
    if (activeTransitionKey.current !== completedKey) return

    if (releaseTimer.current !== null) window.clearTimeout(releaseTimer.current)
    if (fallbackTimer.current !== null) window.clearTimeout(fallbackTimer.current)
    releaseTimer.current = null
    fallbackTimer.current = null
    activeTransitionKey.current = null
    timelineCompleteKey.current = null
    setWaitingForDestination(false)
    setTransitionKey((current) => (current === completedKey ? null : current))
  }, [])

  const releaseAfterPaint = useCallback(
    (completedKey: number) => {
      if (releaseTimer.current !== null) window.clearTimeout(releaseTimer.current)
      releaseTimer.current = window.setTimeout(
        () => releaseTransition(completedKey),
        DESTINATION_RELEASE_DELAY_MS,
      )
    },
    [releaseTransition],
  )

  const finishTransition = useCallback(
    (completedKey: number) => {
      if (activeTransitionKey.current !== completedKey) return

      timelineCompleteKey.current = completedKey
      if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        releaseTransition(completedKey)
        return
      }

      if (destinationReady.current) {
        releaseAfterPaint(completedKey)
        return
      }

      setWaitingForDestination(true)
      fallbackTimer.current = window.setTimeout(
        () => releaseTransition(completedKey),
        DESTINATION_READY_FALLBACK_MS,
      )
    },
    [releaseAfterPaint, releaseTransition],
  )

  useEffect(() => {
    const startTransition = (event: Event) => {
      if (
        pathname !== '/student/home' ||
        activeTransitionKey.current !== null
      ) {
        event.preventDefault()
        return
      }

      transitionNonce.current += 1
      activeTransitionKey.current = transitionNonce.current
      destinationReady.current = false
      timelineCompleteKey.current = null
      setWaitingForDestination(false)
      setTransitionKey(activeTransitionKey.current)
    }

    const markDestinationReady = () => {
      if (activeTransitionKey.current === null) return
      destinationReady.current = true
      const completedKey = timelineCompleteKey.current
      if (completedKey === null) return

      if (fallbackTimer.current !== null) window.clearTimeout(fallbackTimer.current)
      fallbackTimer.current = null
      releaseAfterPaint(completedKey)
    }

    window.addEventListener(FOOD_TO_CAMPUSBITE_TRANSITION_EVENT, startTransition)
    window.addEventListener(CAMPUSBITE_DESTINATION_READY_EVENT, markDestinationReady)
    return () => {
      window.removeEventListener(FOOD_TO_CAMPUSBITE_TRANSITION_EVENT, startTransition)
      window.removeEventListener(CAMPUSBITE_DESTINATION_READY_EVENT, markDestinationReady)
      if (releaseTimer.current !== null) window.clearTimeout(releaseTimer.current)
      if (fallbackTimer.current !== null) window.clearTimeout(fallbackTimer.current)
    }
  }, [pathname, releaseAfterPaint])

  return (
    <>
      {transitionKey !== null ? (
        <CampusBiteTransitionOverlay
          key={transitionKey}
          onComplete={finishTransition}
          transitionKey={transitionKey}
          waitingForDestination={waitingForDestination}
        />
      ) : null}
      {hideSharedStudentTopBar ? null : <StudentTopBar />}
      {campusMode ? <CampusBiteBottomNav /> : <StudentBottomNav />}
    </>
  )
}

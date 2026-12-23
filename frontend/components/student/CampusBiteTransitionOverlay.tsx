'use client'

import { useEffect, useState } from 'react'
import Image from 'next/image'
import './modeTransition.css'

const TRANSITION_DURATION_MS = 1700
const REDUCED_MOTION_DURATION_MS = 120

type CampusBiteTransitionOverlayProps = Readonly<{
  transitionKey: number
  waitingForDestination: boolean
  onComplete: (transitionKey: number) => void
}>

export function CampusBiteTransitionOverlay({
  transitionKey,
  waitingForDestination,
  onComplete,
}: CampusBiteTransitionOverlayProps) {
  const [artwork, setArtwork] = useState('/images/campusbite-bg.png')
  const [usedFallback, setUsedFallback] = useState(false)

  useEffect(() => {
    const prefersReducedMotion =
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    const duration = prefersReducedMotion
      ? REDUCED_MOTION_DURATION_MS
      : TRANSITION_DURATION_MS
    const timeoutId = window.setTimeout(() => onComplete(transitionKey), duration)

    return () => window.clearTimeout(timeoutId)
  }, [onComplete, transitionKey])

  return (
    <div
      aria-hidden="true"
      className="campusbite-transition-overlay"
      data-testid="campusbite-transition-overlay"
      data-transition-key={transitionKey}
      data-waiting-for-destination={waitingForDestination ? 'true' : undefined}
    >
      <div className="campusbite-transition-overlay__ambient" />
      <div className="campusbite-transition-overlay__orange" />
      <svg
        aria-hidden="true"
        className="campusbite-transition-overlay__wave"
        preserveAspectRatio="none"
        viewBox="0 0 430 932"
      >
        <defs>
          <linearGradient id="campusbite-transition-wave-gradient" x1="0" x2="1" y1="1" y2="0">
            <stop offset="0" stopColor="#E85D04" />
            <stop offset="0.5" stopColor="#FC8019" />
            <stop offset="1" stopColor="#FFB45C" />
          </linearGradient>
        </defs>
        <path
          className="campusbite-transition-overlay__wave-back"
          d="M470 932H0C102 846 74 789 182 716S292 573 190 489 321 332 207 245 125 116 0 0h470Z"
          fill="url(#campusbite-transition-wave-gradient)"
        />
        <path
          className="campusbite-transition-overlay__wave-front"
          d="M470 932H0C112 849 92 800 215 723s145-123 33-220 102-149 14-241S185 114 66 0h404Z"
          fill="url(#campusbite-transition-wave-gradient)"
        />
      </svg>
      <div className="campusbite-transition-overlay__artwork">
        <Image
          alt=""
          className="campusbite-transition-overlay__artwork-image"
          fill
          onError={() => {
            if (!usedFallback) {
              setArtwork('/images/bg.png')
              setUsedFallback(true)
            }
          }}
          priority
          sizes="(max-width: 430px) 100vw, 430px"
          src={artwork}
          unoptimized
        />
      </div>
      <div className="campusbite-transition-overlay__canvas" />
      <div className="campusbite-transition-overlay__crest">
        <div className="campusbite-transition-overlay__mark">
          <div className="campusbite-transition-overlay__logo-motion">
            <Image
              alt=""
              className="campusbite-transition-overlay__logo"
              height={144}
              src="/images/logo.png"
              unoptimized
              width={144}
            />
          </div>
        </div>
        <span className="campusbite-transition-overlay__wordmark">CampusBite</span>
      </div>
    </div>
  )
}

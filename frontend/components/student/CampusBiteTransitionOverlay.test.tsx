import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { usePathname } from 'next/navigation'
import { CampusBiteHeader } from './CampusBiteHeader'
import { StudentHomeHeader } from './StudentHomeHeader'
import { StudentNavigation } from './StudentNavigation'

const route = vi.hoisted(() => {
  let pathname = '/student/home'
  const listeners = new Set<() => void>()

  return {
    getPathname: () => pathname,
    navigate: (href: string) => {
      pathname = href
      listeners.forEach((listener) => listener())
    },
    subscribe: (listener: () => void) => {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
  }
})
const originalMatchMediaDescriptor = Object.getOwnPropertyDescriptor(window, 'matchMedia')

vi.mock('next/navigation', async () => {
  const React = await vi.importActual<typeof import('react')>('react')
  return {
    usePathname: () =>
      React.useSyncExternalStore(route.subscribe, route.getPathname, route.getPathname),
  }
})

vi.mock('next/link', () => ({
  default: ({
    children,
    className,
    href,
    onClick,
    ...props
  }: {
    children: React.ReactNode
    className?: string
    href: string
    onClick?: (event: React.MouseEvent<HTMLButtonElement>) => void
    [key: string]: unknown
  }) => (
    <button
      className={className}
      data-href={href}
      onClick={(event) => {
        onClick?.(event)
        if (
          !event.defaultPrevented &&
          event.button === 0 &&
          !event.metaKey &&
          !event.ctrlKey &&
          !event.shiftKey &&
          !event.altKey
        ) {
          route.navigate(href)
          if (href === '/student/campusbite') {
            window.dispatchEvent(new Event('campusbite:destination-ready'))
          }
        }
      }}
      type="button"
      {...props}
    >
      {children}
    </button>
  ),
}))

vi.mock('@tanstack/react-query', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@tanstack/react-query')>()
  return {
    ...actual,
    useQuery: () => ({ data: { status: 'ok', database: 'ok' } }),
  }
})

vi.mock('@/components/student/SearchRow', () => ({
  SearchRow: () => null,
}))

vi.mock('@/components/student/CampusBiteBottomNav', () => ({
  CampusBiteBottomNav: () => null,
}))

vi.mock('@/components/student/StudentBottomNav', () => ({
  StudentBottomNav: () => null,
}))

vi.mock('@/components/student/StudentTopBar', () => ({
  StudentTopBar: () => null,
}))

function ModeSwitcherHarness() {
  const pathname = usePathname()
  const headerProps = {
    onSearchChange: vi.fn(),
    onToggleVegetarian: vi.fn(),
    search: '',
    vegetarianOnly: false,
  }

  return (
    <>
      {pathname === '/student/home' ? (
        <StudentHomeHeader {...headerProps} />
      ) : (
        <CampusBiteHeader {...headerProps} />
      )}
      <StudentNavigation />
    </>
  )
}

function renderModeSwitcher() {
  return render(<ModeSwitcherHarness />)
}

describe('CampusBite food-mode transition', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    route.navigate('/student/home')
  })

  afterEach(() => {
    cleanup()
    vi.clearAllTimers()
    vi.useRealTimers()
    vi.clearAllMocks()
    if (originalMatchMediaDescriptor) {
      Object.defineProperty(window, 'matchMedia', originalMatchMediaDescriptor)
    } else {
      Reflect.deleteProperty(window, 'matchMedia')
    }
  })

  it('replays on Food → CampusBite → Food → CampusBite and cleans each transition', () => {
    renderModeSwitcher()

    expect(screen.queryByTestId('campusbite-transition-overlay')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'SVCE Campus' }))
    expect(screen.queryByTestId('campusbite-transition-overlay')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Food' }))
    expect(screen.queryByTestId('campusbite-transition-overlay')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'CampusBite' }))
    const firstTransition = screen.getByTestId('campusbite-transition-overlay')
    const firstKey = Number(firstTransition.getAttribute('data-transition-key'))
    expect(firstTransition).toBeInTheDocument()

    act(() => vi.advanceTimersByTime(1750))
    expect(screen.queryByTestId('campusbite-transition-overlay')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Food' }))
    expect(screen.queryByTestId('campusbite-transition-overlay')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'CampusBite' }))
    const secondTransition = screen.getByTestId('campusbite-transition-overlay')
    expect(Number(secondTransition.getAttribute('data-transition-key'))).toBeGreaterThan(firstKey)
    expect(screen.getByRole('button', { name: 'CampusBite' })).toHaveAttribute(
      'aria-current',
      'page',
    )

    act(() => vi.advanceTimersByTime(1699))
    expect(screen.getByTestId('campusbite-transition-overlay')).toBeInTheDocument()

    act(() => vi.advanceTimersByTime(1))
    expect(screen.getByTestId('campusbite-transition-overlay')).toBeInTheDocument()

    act(() => vi.advanceTimersByTime(50))
    expect(screen.queryByTestId('campusbite-transition-overlay')).not.toBeInTheDocument()
  })

  it('ignores a duplicate trigger while a transition is active', () => {
    renderModeSwitcher()
    let firstAccepted = false
    act(() => {
      firstAccepted = window.dispatchEvent(
        new Event('campusbite:food-to-campus-transition', { cancelable: true }),
      )
    })
    act(() => window.dispatchEvent(new Event('campusbite:destination-ready')))
    expect(firstAccepted).toBe(true)
    const firstKey = Number(
      screen.getByTestId('campusbite-transition-overlay').getAttribute('data-transition-key'),
    )
    act(() => vi.advanceTimersByTime(400))
    let duplicateAccepted = true
    act(() => {
      duplicateAccepted = window.dispatchEvent(
        new Event('campusbite:food-to-campus-transition', { cancelable: true }),
      )
    })

    expect(duplicateAccepted).toBe(false)
    expect(
      Number(
        screen.getByTestId('campusbite-transition-overlay').getAttribute('data-transition-key'),
      ),
    ).toBe(firstKey)

    act(() => vi.advanceTimersByTime(1300))
    expect(screen.getByTestId('campusbite-transition-overlay')).toBeInTheDocument()
    act(() => vi.advanceTimersByTime(50))
    expect(screen.queryByTestId('campusbite-transition-overlay')).not.toBeInTheDocument()
  })

  it('holds a painted transition frame until the destination artwork is ready', () => {
    renderModeSwitcher()
    act(() => {
      window.dispatchEvent(
        new Event('campusbite:food-to-campus-transition', { cancelable: true }),
      )
    })

    act(() => vi.advanceTimersByTime(1700))
    expect(screen.getByTestId('campusbite-transition-overlay')).toHaveAttribute(
      'data-waiting-for-destination',
      'true',
    )

    act(() => window.dispatchEvent(new Event('campusbite:destination-ready')))
    act(() => vi.advanceTimersByTime(50))
    expect(screen.queryByTestId('campusbite-transition-overlay')).not.toBeInTheDocument()
  })

  it('does not transition for modified CampusBite clicks or CampusBite → Food', () => {
    renderModeSwitcher()
    fireEvent.click(screen.getByRole('button', { name: 'CampusBite' }), {
      ctrlKey: true,
    })
    expect(screen.queryByTestId('campusbite-transition-overlay')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'CampusBite' }))
    expect(screen.getByTestId('campusbite-transition-overlay')).toBeInTheDocument()
    act(() => vi.advanceTimersByTime(1700))
    act(() => vi.advanceTimersByTime(50))

    fireEvent.click(screen.getByRole('button', { name: 'Food' }))
    expect(screen.queryByTestId('campusbite-transition-overlay')).not.toBeInTheDocument()
  })

  it('does not transition on a direct CampusBite route load', () => {
    route.navigate('/student/campusbite')
    renderModeSwitcher()

    expect(screen.queryByTestId('campusbite-transition-overlay')).not.toBeInTheDocument()
    const transitionEvent = new Event('campusbite:food-to-campus-transition', {
      cancelable: true,
    })
    expect(window.dispatchEvent(transitionEvent)).toBe(false)
    expect(screen.queryByTestId('campusbite-transition-overlay')).not.toBeInTheDocument()
  })

  it('clears its completion timer when the transition is unmounted', () => {
    const { unmount } = renderModeSwitcher()
    fireEvent.click(screen.getByRole('button', { name: 'CampusBite' }))
    expect(vi.getTimerCount()).toBeGreaterThan(0)

    unmount()

    expect(vi.getTimerCount()).toBe(0)
  })

  it('uses a 120ms opacity-only completion for reduced motion', () => {
    Object.defineProperty(window, 'matchMedia', {
      configurable: true,
      value: () => ({ matches: true }),
    })
    renderModeSwitcher()
    act(() => {
      window.dispatchEvent(
        new Event('campusbite:food-to-campus-transition', { cancelable: true }),
      )
    })

    act(() => vi.advanceTimersByTime(119))
    expect(screen.getByTestId('campusbite-transition-overlay')).toBeInTheDocument()

    act(() => vi.advanceTimersByTime(1))
    expect(screen.queryByTestId('campusbite-transition-overlay')).not.toBeInTheDocument()
  })
})

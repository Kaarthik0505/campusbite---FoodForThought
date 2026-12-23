import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { StudentNavigation } from './StudentNavigation'

const route = vi.hoisted(() => ({ pathname: '/student/orders' }))

vi.mock('next/navigation', () => ({
  usePathname: () => route.pathname,
}))

vi.mock('@/components/student/StudentTopBar', () => ({
  StudentTopBar: () => <header data-testid="shared-student-top-bar" />,
}))

vi.mock('@/components/student/CampusBiteBottomNav', () => ({
  CampusBiteBottomNav: () => (
    <nav aria-label="CampusBite navigation">
      <span aria-current="page" data-testid="active-campusbite-tab">
        My Orders
      </span>
    </nav>
  ),
}))

vi.mock('@/components/student/StudentBottomNav', () => ({
  StudentBottomNav: () => <nav aria-label="Student navigation" />,
}))

describe('StudentNavigation', () => {
  beforeEach(() => {
    route.pathname = '/student/orders'
  })

  it('omits the shared campus header on My Orders and keeps the CampusBite tab active', () => {
    render(<StudentNavigation />)

    expect(screen.queryByTestId('shared-student-top-bar')).not.toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'CampusBite navigation' })).toBeInTheDocument()
    expect(screen.getByTestId('active-campusbite-tab')).toHaveTextContent('My Orders')
    expect(screen.getByTestId('active-campusbite-tab')).toHaveAttribute('aria-current', 'page')
  })
})

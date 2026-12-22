import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { SlotRead } from '@/types/api'
import { CampusSlotCard, CampusSlotSkeleton } from './CampusSlotCard'

const slot: SlotRead = {
  id: 37,
  created_at: '2026-01-01T12:00:00Z',
  updated_at: '2026-01-01T12:00:00Z',
  campus_id: 4,
  restaurant_id: 12,
  creator_id: 8,
  status: 'OPEN',
  duration_minutes: 45,
  starts_at: '2026-01-01T12:00:00Z',
  expires_at: '2026-01-01T12:45:00Z',
  restaurant_name: 'North Campus Kitchen',
  cuisine_type: 'South Indian',
  participant_count: 5,
  is_joined: false,
}

describe('CampusSlotCard', () => {
  it('renders identifiers, cutoff time, participant count, and action from slot data', () => {
    render(<CampusSlotCard slot={slot} />)

    expect(screen.getByText('North Campus Kitchen')).toBeInTheDocument()
    expect(screen.getAllByText(/Cutoff\s+6:15 pm/)).toHaveLength(2)
    expect(screen.getByText(/Slot ID: 37/)).toBeInTheDocument()
    expect(screen.getByText('5', { exact: true })).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /North Campus Kitchen.*Join Slot/ }),
    ).toHaveAttribute('href', '/student/slots/37')
  })

  it('shows a card-sized loading placeholder', () => {
    const { container } = render(<CampusSlotSkeleton />)

    expect(container.firstElementChild).toHaveClass('min-h-[136px]')
    expect(container.firstElementChild).toHaveAttribute('aria-hidden', 'true')
  })
})

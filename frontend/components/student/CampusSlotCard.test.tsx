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
    const cutoffTime = new Intl.DateTimeFormat('en-IN', {
      hour: 'numeric',
      minute: '2-digit',
    }).format(new Date(slot.expires_at))

    expect(screen.getByText('North Campus Kitchen')).toBeInTheDocument()
    expect(
      screen.getByText(`Slot ID: 37 · Cutoff ${cutoffTime}`),
    ).toBeInTheDocument()
    expect(screen.getByText('5 Joined')).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /North Campus Kitchen.*Join Slot/ }),
    ).toHaveAttribute('href', '/student/slots/37')
    expect(screen.queryByText(/CB-2410|12:45 PM|8 Joined/)).not.toBeInTheDocument()
  })

  it('shows a card-sized loading placeholder', () => {
    const { container } = render(<CampusSlotSkeleton />)

    expect(container.firstElementChild).toHaveClass('min-h-[112px]')
    expect(container.firstElementChild).toHaveAttribute('aria-hidden', 'true')
  })
})

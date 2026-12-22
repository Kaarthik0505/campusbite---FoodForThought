import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { SlotRead } from '@/types/api'
import { CampusSlotsSection } from './CampusSlotsSection'

const slots: SlotRead[] = [
  {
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
  },
  {
    id: 38,
    created_at: '2026-01-01T12:00:00Z',
    updated_at: '2026-01-01T12:00:00Z',
    campus_id: 4,
    restaurant_id: 13,
    creator_id: 9,
    status: 'OPEN',
    duration_minutes: 45,
    starts_at: '2026-01-01T12:00:00Z',
    expires_at: '2026-01-01T13:00:00Z',
    restaurant_name: 'Library Cafe',
    cuisine_type: 'Cafe',
    participant_count: 3,
    is_joined: true,
  },
]

const defaultProps = {
  hasError: false,
  isLoading: false,
  joinError: false,
  joiningSlotId: null,
  onJoin: vi.fn(),
  onRetry: vi.fn(),
}

describe('CampusSlotsSection', () => {
  it('shows only the create card when there are no open slots', () => {
    render(<CampusSlotsSection {...defaultProps} slots={[]} />)

    expect(screen.getByText('+ Create New Slot')).toBeInTheDocument()
    expect(screen.getByText('Start a group order batch')).toBeInTheDocument()
    expect(screen.getByText('Create')).toHaveClass('whitespace-nowrap')
    expect(screen.queryByText('No open slots right now')).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /North Campus Kitchen/ })).toBeNull()
  })

  it('renders every provided live slot', () => {
    render(<CampusSlotsSection {...defaultProps} slots={slots} />)

    expect(screen.getByRole('button', { name: /Join Slot/ })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Order Now' })).toHaveAttribute(
      'href',
      '/student/outlets?slotId=38&outletId=13',
    )
    expect(screen.getByLabelText('5 participants')).toBeInTheDocument()
    expect(screen.getByLabelText('3 participants')).toBeInTheDocument()
  })

  it('renders card skeletons while loading', () => {
    const { container } = render(
      <CampusSlotsSection {...defaultProps} isLoading slots={[]} />,
    )

    expect(screen.getByRole('status', { name: 'Loading active campus slots' })).toBeInTheDocument()
    const skeletonCards = [...container.querySelectorAll('[aria-hidden="true"]')].filter(
      (element) => element.classList.contains('min-h-[136px]'),
    )
    expect(skeletonCards).toHaveLength(2)
    expect(screen.getByText('+ Create New Slot')).toBeInTheDocument()
  })

  it('offers retry alongside the create card on error', () => {
    const onRetry = vi.fn()
    render(
      <CampusSlotsSection
        {...defaultProps}
        hasError
        isLoading={false}
        onRetry={onRetry}
        slots={[]}
      />,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(onRetry).toHaveBeenCalledOnce()
    expect(screen.getByText('+ Create New Slot')).toBeInTheDocument()
  })
})

import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { RestaurantRead, SlotRead } from '@/types/api'
import { CampusSlotListCard } from './CampusSlotListCard'

const slot: SlotRead = {
  id: 374,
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
  is_joined: true,
}

const outlet: RestaurantRead & { imageUrl: string } = {
  id: 12,
  campus_id: 4,
  name: 'North Campus Kitchen',
  cuisine_type: 'South Indian',
  base_delivery_fee: '0',
  is_active: true,
  campus_name: 'North Campus',
  pickup_point_name: 'Main Canteen',
  description: '',
  available_menu_item_count: 4,
  imageUrl: '/images/outlet-photo.jpg',
}

describe('CampusSlotListCard', () => {
  it('renders live slot details, outlet photo, and the order action for joined users', () => {
    render(
      <CampusSlotListCard
        now={new Date('2026-01-01T12:18:00Z').getTime()}
        outlet={outlet}
        slot={slot}
      />,
    )

    expect(screen.getByText('North Campus Kitchen')).toBeInTheDocument()
    expect(screen.getByText('Main Canteen · South Indian')).toBeInTheDocument()
    expect(screen.getByText('5 participants')).toBeInTheDocument()
    expect(screen.getByText('27m 00s')).toBeInTheDocument()
    expect(screen.getByText('45 min duration')).toBeInTheDocument()
    expect(screen.getByText('You joined this slot')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'North Campus Kitchen outlet photo' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Order Now' })).toHaveAttribute(
      'href',
      '/student/outlets?slotId=374&outletId=12',
    )
  })

  it('shows a closed slot status, conditional membership, and a view action', () => {
    const closedSlot = { ...slot, status: 'EXPIRED' as const, is_joined: false }
    render(
      <CampusSlotListCard
        closed
        now={Date.now()}
        outlet={outlet}
        slot={closedSlot}
      />,
    )

    expect(screen.getByText('EXPIRED')).toBeInTheDocument()
    expect(screen.getByText('Closed')).toBeInTheDocument()
    expect(screen.queryByText('You joined this slot')).not.toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'North Campus Kitchen outlet photo' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'View Slot' })).toHaveAttribute(
      'href',
      '/student/outlets?outletId=12',
    )
  })

  it('lets an unjoined student start the live join action', () => {
    const onJoin = vi.fn()
    render(
      <CampusSlotListCard
        now={Date.now()}
        onJoin={onJoin}
        slot={{ ...slot, is_joined: false }}
      />,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Join Slot' }))
    expect(onJoin).toHaveBeenCalledOnce()
  })
})

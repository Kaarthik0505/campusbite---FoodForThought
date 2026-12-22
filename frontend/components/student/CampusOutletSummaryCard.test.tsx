import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { RestaurantRead, SlotRead } from '@/types/api'
import { CampusOutletSummaryCard } from './CampusOutletSummaryCard'

const restaurant: RestaurantRead & { imageUrl: string } = {
  id: 8,
  campus_id: 2,
  name: 'East Courtyard Cafe',
  cuisine_type: 'South Indian',
  base_delivery_fee: '42.50',
  is_active: true,
  campus_name: 'East Campus',
  pickup_point_name: 'Library Entrance',
  description: '',
  available_menu_item_count: 9,
  imageUrl: '/images/southside-bowl.svg',
}

const slot: SlotRead = {
  id: 81,
  created_at: '2026-01-01T12:00:00Z',
  updated_at: '2026-01-01T12:00:00Z',
  campus_id: 2,
  restaurant_id: 8,
  creator_id: 3,
  status: 'OPEN',
  duration_minutes: 35,
  starts_at: '2026-01-01T12:00:00Z',
  expires_at: '2026-01-01T12:35:00Z',
  restaurant_name: restaurant.name,
  cuisine_type: restaurant.cuisine_type,
  participant_count: 6,
  is_joined: true,
}

describe('CampusOutletSummaryCard', () => {
  it('renders outlet metadata and active slot values from query data', () => {
    render(
      <CampusOutletSummaryCard
        activeSlot={slot}
        countdown="18m 24s"
        menuItemCount={11}
        restaurant={restaurant}
      />,
    )

    expect(screen.getByRole('heading', { name: restaurant.name })).toBeInTheDocument()
    expect(screen.getByText('11 menu items')).toBeInTheDocument()
    expect(screen.getByText(/₹42\.50/)).toBeInTheDocument()
    expect(screen.getByText('Library Entrance')).toBeInTheDocument()
    expect(screen.getByText('18m 24s')).toBeInTheDocument()
    expect(screen.getByText('6 participants')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: `${restaurant.name} outlet photo` })).toBeInTheDocument()
  })

  it('omits active-slot status and participant details without an active slot', () => {
    render(
      <CampusOutletSummaryCard
        activeSlot={null}
        countdown={null}
        menuItemCount={restaurant.available_menu_item_count}
        restaurant={restaurant}
      />,
    )

    expect(screen.queryByText('Active slot')).not.toBeInTheDocument()
    expect(screen.queryByText('6 participants')).not.toBeInTheDocument()
  })
})

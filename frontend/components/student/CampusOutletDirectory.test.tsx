import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { RestaurantRead } from '@/types/api'
import { CampusOutletDirectory } from './CampusOutletDirectory'

const restaurants: RestaurantRead[] = [
  {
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
  },
]

describe('CampusOutletDirectory', () => {
  it('uses the fetched outlet data and selects the requested outlet', () => {
    const onSelect = vi.fn()
    render(
      <CampusOutletDirectory
        onSelect={onSelect}
        restaurants={restaurants}
        selectedRestaurantId={null}
      />,
    )

    fireEvent.click(screen.getByRole('button', { name: /East Courtyard Cafe/ }))
    expect(screen.getByText('South Indian · Library Entrance')).toBeInTheDocument()
    expect(onSelect).toHaveBeenCalledWith(8)
  })

  it('shows an empty message when no live outlets match', () => {
    render(
      <CampusOutletDirectory
        onSelect={vi.fn()}
        restaurants={[]}
        selectedRestaurantId={null}
      />,
    )

    expect(screen.getByText('No campus outlets match your search.')).toBeInTheDocument()
  })
})

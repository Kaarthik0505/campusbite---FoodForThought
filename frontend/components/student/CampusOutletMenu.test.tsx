import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { MenuItemRead } from '@/types/api'
import {
  CampusOutletMenu,
  filterCampusMenuItems,
  type CampusMenuFilter,
} from './CampusOutletMenu'

type TestMenuItem = MenuItemRead & {
  imageUrl?: string
  is_vegetarian?: boolean
  is_bestseller?: boolean
}

const items: TestMenuItem[] = [
  {
    id: 21,
    restaurant_id: 3,
    name: 'Roasted Vegetable Bowl',
    description: 'Seasonal vegetables with rice',
    price: '185.00',
    is_available: true,
    load_units: 1,
    imageUrl: '/images/campus-kitchen.svg',
    is_vegetarian: true,
    is_bestseller: true,
  },
  {
    id: 22,
    restaurant_id: 3,
    name: 'Grilled Chicken Bowl',
    description: 'Grilled chicken with rice',
    price: '220.00',
    is_available: true,
    load_units: 1,
    is_vegetarian: false,
    is_bestseller: false,
  },
]

describe('CampusOutletMenu', () => {
  it('filters live menu items by search, dietary flags, and bestseller data', () => {
    expect(filterCampusMenuItems(items, '', 'VEG', false).map((item) => item.id)).toEqual([21])
    expect(filterCampusMenuItems(items, '', 'NON_VEG', false).map((item) => item.id)).toEqual([22])
    expect(filterCampusMenuItems(items, '', 'BESTSELLERS', false).map((item) => item.id)).toEqual([21])
    expect(filterCampusMenuItems(items, 'grilled', 'ALL', false).map((item) => item.id)).toEqual([22])
    expect(filterCampusMenuItems(items, '', 'ALL', true).map((item) => item.id)).toEqual([21])
  })

  it('renders the live thumbnail and gates Add when no joined slot is active', () => {
    const onFilterChange = vi.fn<(filter: CampusMenuFilter) => void>()
    render(
      <CampusOutletMenu
        canAddItems={false}
        disabledDescriptionId="slot-gate"
        filter="ALL"
        items={items}
        onAdd={vi.fn()}
        onDecrement={vi.fn()}
        onFilterChange={onFilterChange}
        onIncrement={vi.fn()}
        onSearchChange={vi.fn()}
        quantities={{}}
        search=""
        vegetarianOnly={false}
      />,
    )

    expect(screen.getByRole('img', { name: 'Roasted Vegetable Bowl dish photo' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Add Roasted Vegetable Bowl' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Veg only' }))
    expect(onFilterChange).toHaveBeenCalledWith('VEG')
  })

  it('switches a failed dish photo to a verified local photo', () => {
    const item = {
      ...items[0],
      name: 'Chicken Tikka Wrap',
      imageUrl: '/food-images/menu/chicken-tikka-wrap.jpg',
    }
    render(
      <CampusOutletMenu
        canAddItems
        disabledDescriptionId="slot-gate"
        filter="ALL"
        items={[item]}
        onAdd={vi.fn()}
        onDecrement={vi.fn()}
        onFilterChange={vi.fn()}
        onIncrement={vi.fn()}
        onSearchChange={vi.fn()}
        quantities={{}}
        search=""
        vegetarianOnly={false}
      />,
    )

    fireEvent.error(screen.getByRole('img', { name: 'Chicken Tikka Wrap dish photo' }))

    expect(screen.getByTestId('menu-item-photo')).toHaveAttribute(
      'src',
      expect.stringContaining('idli-sambar.png'),
    )
  })
})

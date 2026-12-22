import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { SlotRead } from '@/types/api'
import {
  CampusSlotStatusFilter,
  filterSlotsByStatus,
  type SlotStatusFilter,
} from './CampusSlotStatusFilter'

const slots: SlotRead[] = [
  { id: 1, campus_id: 1, restaurant_id: 1, creator_id: 1, status: 'OPEN', duration_minutes: 45, created_at: '', updated_at: '', starts_at: '', expires_at: '', restaurant_name: 'Outlet One', cuisine_type: 'Indian', participant_count: 2, is_joined: false },
  { id: 2, campus_id: 1, restaurant_id: 1, creator_id: 1, status: 'EXPIRED', duration_minutes: 45, created_at: '', updated_at: '', starts_at: '', expires_at: '', restaurant_name: 'Outlet Two', cuisine_type: 'Indian', participant_count: 3, is_joined: false },
  { id: 3, campus_id: 1, restaurant_id: 1, creator_id: 1, status: 'CANCELLED', duration_minutes: 45, created_at: '', updated_at: '', starts_at: '', expires_at: '', restaurant_name: 'Outlet Three', cuisine_type: 'Indian', participant_count: 4, is_joined: false },
]

describe('CampusSlotStatusFilter', () => {
  it('only offers Cancelled when the live slots include that status', () => {
    const onChange = vi.fn<(value: SlotStatusFilter) => void>()
    const { rerender } = render(
      <CampusSlotStatusFilter cancelledAvailable={false} onChange={onChange} value="ALL" />,
    )

    expect(screen.queryByRole('button', { name: 'Cancelled' })).not.toBeInTheDocument()
    rerender(
      <CampusSlotStatusFilter cancelledAvailable onChange={onChange} value="ALL" />,
    )
    rerender(
      <CampusSlotStatusFilter cancelledAvailable onChange={onChange} value="CANCELLED" />,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Cancelled' }))

    expect(onChange).toHaveBeenCalledWith('CANCELLED')
    expect(screen.getByRole('button', { name: 'Cancelled' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
  })

  it('filters live slot data by open, closed, expired, and cancelled status', () => {
    expect(filterSlotsByStatus(slots, 'OPEN').map((slot) => slot.id)).toEqual([1])
    expect(filterSlotsByStatus(slots, 'CLOSED').map((slot) => slot.id)).toEqual([2, 3])
    expect(filterSlotsByStatus(slots, 'EXPIRED').map((slot) => slot.id)).toEqual([2])
    expect(filterSlotsByStatus(slots, 'CANCELLED').map((slot) => slot.id)).toEqual([3])
  })
})

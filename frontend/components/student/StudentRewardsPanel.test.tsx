import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { StudentRewardsRead } from '@/types/api'
import { StudentRewardsPanel } from './StudentRewardsPanel'

const rewards: StudentRewardsRead = {
  balance_coins: 25,
  entries: [
    {
      id: 8,
      slot_id: 31,
      participant_count: 4,
      coins: 10,
      created_at: '2026-12-22T12:00:00Z',
      updated_at: '2026-12-22T12:00:00Z',
    },
  ],
}

describe('StudentRewardsPanel', () => {
  it('shows the live coin balance and slot reward history', () => {
    render(
      <StudentRewardsPanel
        data={rewards}
        isError={false}
        isLoading={false}
        onRetry={vi.fn()}
        showViewAll
      />,
    )

    expect(screen.getByText('25')).toBeInTheDocument()
    expect(screen.getByText('Slot #31')).toBeInTheDocument()
    expect(screen.getByText('4 paid participants')).toBeInTheDocument()
    expect(screen.getByText('+10 coins')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'View all' })).toHaveAttribute(
      'href',
      '/student/profile/rewards',
    )
  })

  it('offers a retry when rewards cannot be loaded', () => {
    const onRetry = vi.fn()
    render(
      <StudentRewardsPanel
        isError
        isLoading={false}
        onRetry={onRetry}
      />,
    )

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Student rewards could not be loaded.',
    )
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(onRetry).toHaveBeenCalledOnce()
  })
})

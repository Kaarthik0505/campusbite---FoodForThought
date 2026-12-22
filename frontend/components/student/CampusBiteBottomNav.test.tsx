import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { CampusBiteBottomNav } from './CampusBiteBottomNav'

vi.mock('next/navigation', () => ({
  usePathname: () => '/student/campusbite',
}))

describe('CampusBiteBottomNav', () => {
  it('uses a vector icon instead of the brand image for the CampusBite tab', () => {
    render(<CampusBiteBottomNav />)

    const campusBiteLink = screen.getByRole('link', { name: 'CampusBite' })
    expect(campusBiteLink.querySelector('svg')).toBeInTheDocument()
    expect(campusBiteLink.querySelector('img')).not.toBeInTheDocument()
  })
})

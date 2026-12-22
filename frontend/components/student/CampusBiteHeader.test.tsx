import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { CampusBiteHeader } from './CampusBiteHeader'

const props = {
  onSearchChange: vi.fn(),
  onToggleVegetarian: vi.fn(),
  search: '',
  vegetarianOnly: false,
}

describe('CampusBiteHeader', () => {
  afterEach(() => {
    vi.useRealTimers()
    vi.clearAllMocks()
  })

  it('rotates campus search prompts and pauses while focused or searching', () => {
    vi.useFakeTimers()
    const { rerender } = render(<CampusBiteHeader {...props} />)
    const input = screen.getByRole('searchbox', {
      name: 'Search slots, campus outlets, or dishes',
    })

    expect(input).toHaveAttribute(
      'placeholder',
      "Search for 'Masala dosa & filter coffee'",
    )

    act(() => {
      vi.advanceTimersByTime(2800)
    })
    expect(input).toHaveAttribute(
      'placeholder',
      "Search for 'Quick biryani before class'",
    )

    fireEvent.change(input, { target: { value: 'dosa' } })
    expect(props.onSearchChange).toHaveBeenCalledWith('dosa')
    fireEvent.focus(input)
    act(() => {
      vi.advanceTimersByTime(5600)
    })
    expect(input).toHaveAttribute(
      'placeholder',
      "Search for 'Quick biryani before class'",
    )

    fireEvent.blur(input)
    rerender(<CampusBiteHeader {...props} search="dosa" />)
    act(() => {
      vi.advanceTimersByTime(5600)
    })
    expect(input).toHaveAttribute(
      'placeholder',
      "Search for 'Quick biryani before class'",
    )
  })

  it('renders the supplied logo in the CampusBite switcher', () => {
    render(<CampusBiteHeader {...props} />)

    const image = document.querySelector('img[src="/images/logo.png"]')
    expect(image).toBeInTheDocument()
    expect(image).toHaveAttribute('width', '32')
    expect(image).toHaveAttribute('height', '32')
  })
})

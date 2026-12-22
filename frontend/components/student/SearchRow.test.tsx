import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { SearchRow } from './SearchRow'

describe('SearchRow rotating prompt', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('slides to the next phrase every 2.9 seconds', () => {
    vi.useFakeTimers()
    const { container } = render(
      <SearchRow
        onChange={vi.fn()}
        onToggleVegetarian={vi.fn()}
        value=""
        vegetarianOnly={false}
      />,
    )
    const track = container.querySelector('.transition-transform')
    const phrases = container.querySelectorAll('.transition-opacity')
    const promptViewport = container.querySelector('.overflow-hidden')

    expect(promptViewport).toHaveClass('top-1/2', '-translate-y-1/2', 'overflow-hidden')
    expect(promptViewport).not.toHaveClass('items-center')
    expect(track).toHaveStyle({ transform: 'translateY(0px)' })
    expect(track).toHaveClass('duration-300', 'ease-in-out')
    expect(phrases[0]).toHaveStyle({ opacity: '1' })

    act(() => {
      vi.advanceTimersByTime(2900)
    })

    expect(track).toHaveStyle({ transform: 'translateY(-20px)' })
    expect(phrases[0]).toHaveStyle({ opacity: '0' })
    expect(phrases[1]).toHaveStyle({ opacity: '1' })
  })

  it('pauses while focused and resumes after blur', () => {
    vi.useFakeTimers()
    const { container } = render(
      <SearchRow
        onChange={vi.fn()}
        onToggleVegetarian={vi.fn()}
        value=""
        vegetarianOnly={false}
      />,
    )
    const input = screen.getByRole('searchbox')

    fireEvent.focus(input)
    act(() => {
      vi.advanceTimersByTime(6000)
    })
    expect(container.querySelector('.transition-transform')).toBeNull()

    fireEvent.blur(input)
    act(() => {
      vi.advanceTimersByTime(2900)
    })
    expect(container.querySelector('.transition-transform')).toHaveStyle({
      transform: 'translateY(-20px)',
    })
  })

  it('retains the accessible search label and pauses when the user types', () => {
    vi.useFakeTimers()
    const onChange = vi.fn()
    const props = {
      onChange,
      onToggleVegetarian: vi.fn(),
      vegetarianOnly: false,
    }
    const { container, rerender } = render(
      <SearchRow {...props} value="" />,
    )
    const input = screen.getByRole('searchbox', {
      name: 'Search demo restaurants, cuisines, or food categories',
    })

    fireEvent.change(input, { target: { value: 'dosa' } })
    expect(onChange).toHaveBeenCalledWith('dosa')
    rerender(<SearchRow {...props} value="dosa" />)

    act(() => {
      vi.advanceTimersByTime(6000)
    })
    expect(container.querySelector('.transition-transform')).toBeNull()
    expect(input).toHaveAttribute(
      'placeholder',
      "Search for 'Something light to eat'",
    )
  })
})

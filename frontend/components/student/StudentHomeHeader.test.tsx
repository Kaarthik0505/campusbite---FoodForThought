import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { StudentHomeHeader } from './StudentHomeHeader'

vi.mock('@/services/api/client', () => ({
  healthQuery: vi.fn().mockResolvedValue({ status: 'ok', database: 'ok' }),
}))

describe('StudentHomeHeader', () => {
  it('uses the CampusBite logo in the Food header switcher', () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    render(
      <QueryClientProvider client={queryClient}>
        <StudentHomeHeader
          onSearchChange={vi.fn()}
          onToggleVegetarian={vi.fn()}
          search=""
          vegetarianOnly={false}
        />
      </QueryClientProvider>,
    )

    const campusBiteLink = screen.getByRole('link', { name: 'CampusBite' })
    expect(campusBiteLink.querySelector('img')).toHaveAttribute(
      'src',
      '/images/logo.png',
    )
  })
})

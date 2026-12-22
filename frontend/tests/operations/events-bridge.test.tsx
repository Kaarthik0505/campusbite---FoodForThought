import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render } from '@testing-library/react'
import { createElement, type ReactNode } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { OperationsEventsBridge } from '@/components/operations/OperationsEventsBridge'
import type { CampusBiteEvent } from '@/types/websocket'

const websocketMocks = vi.hoisted(() => ({
  eventHandler: undefined as ((event: CampusBiteEvent) => void) | undefined,
  subscribe: vi.fn(),
}))

vi.mock('@/services/websocket/client', () => ({
  useCampusBiteWebSocket: (handler: (event: CampusBiteEvent) => void) => {
    websocketMocks.eventHandler = handler
    return { subscribe: websocketMocks.subscribe, status: 'connecting' }
  },
}))

vi.mock('@/store/useAuthStore', () => ({
  useAuthStore: (selector: (state: { accessToken: string }) => unknown) =>
    selector({ accessToken: 'test-token' }),
}))

function wrapper(client: QueryClient) {
  return function QueryWrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client }, children)
  }
}

describe('operations event bridge', () => {
  it.each(['batch.ready', 'fleet.allocated', 'fleet.progress'] as const)(
    'invalidates operations data for %s',
    (eventType) => {
      const client = new QueryClient()
      const invalidate = vi.spyOn(client, 'invalidateQueries')
      render(<OperationsEventsBridge />, { wrapper: wrapper(client) })

      act(() => {
        websocketMocks.eventHandler?.({
          event_id: '123e4567-e89b-12d3-a456-426614174000',
          event_type: eventType,
          occurred_at: '2025-01-01T00:00:00Z',
          entity_id: '7',
          payload: {},
        })
      })

      expect(invalidate).toHaveBeenCalledWith({ queryKey: ['operations'] })
    },
  )
})

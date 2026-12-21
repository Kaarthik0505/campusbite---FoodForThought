import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authApi } from '@/services/api/client'
import { useCampusBiteWebSocket } from './client'

const authState = vi.hoisted(() => ({
  accessToken: 'student-a-token',
  userId: 1,
}))

vi.mock('@/store/useAuthStore', () => ({
  useAuthStore: (
    selector: (state: {
      accessToken: string | null
      user: { id: number } | null
    }) => unknown,
  ) =>
    selector({
      accessToken: authState.accessToken,
      user: { id: authState.userId },
    }),
}))

class FakeWebSocket {
  static readonly OPEN = 1
  static instances: FakeWebSocket[] = []

  readonly sent: string[] = []
  readyState = 0
  onopen: ((event: Event) => void) | null = null
  onmessage: ((event: MessageEvent) => void) | null = null
  onerror: ((event: Event) => void) | null = null
  onclose: ((event: CloseEvent) => void) | null = null

  constructor(readonly url: string) {
    FakeWebSocket.instances.push(this)
  }

  send(message: string): void {
    this.sent.push(message)
  }

  open(): void {
    this.readyState = FakeWebSocket.OPEN
    this.onopen?.(new Event('open'))
  }

  close(): void {
    this.readyState = 3
    this.onclose?.(new CloseEvent('close'))
  }

  receive(data: string): void {
    this.onmessage?.({ data } as MessageEvent)
  }
}

const event = {
  event_id: '00000000-0000-4000-8000-000000000041',
  event_type: 'batch.updated',
  occurred_at: '2026-12-21T10:00:00Z',
  entity_id: '41',
  payload: { status: 'READY' },
}

describe('useCampusBiteWebSocket', () => {
  beforeEach(() => {
    FakeWebSocket.instances = []
    vi.stubGlobal('WebSocket', FakeWebSocket)
    vi.spyOn(authApi, 'websocketTicket').mockResolvedValue({
      ticket: 'one-use-ticket',
      expires_in: 60,
    })
  })

  afterEach(() => {
    cleanup()
    vi.useRealTimers()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('reconnects, refetches a ticket and resubscribes once per room', async () => {
    vi.useFakeTimers()
    const { result } = renderHook(() => useCampusBiteWebSocket(vi.fn()))
    await act(async () => {
      await Promise.resolve()
    })

    const firstSocket = FakeWebSocket.instances[0]
    expect(firstSocket).toBeDefined()
    act(() => firstSocket.open())
    const subscription = { action: 'subscribe', scope: 'order', entity_id: 41 } as const
    act(() => {
      result.current.subscribe(subscription)
      result.current.subscribe(subscription)
    })
    expect(firstSocket.sent).toEqual([JSON.stringify(subscription)])

    act(() => firstSocket.close())
    expect(result.current.status).toBe('connecting')
    await act(async () => {
      await vi.advanceTimersByTimeAsync(500)
    })

    const secondSocket = FakeWebSocket.instances[1]
    expect(secondSocket).toBeDefined()
    act(() => secondSocket.open())

    expect(result.current.status).toBe('connected')
    expect(authApi.websocketTicket).toHaveBeenCalledTimes(2)
    expect(secondSocket.sent).toEqual([JSON.stringify(subscription)])
  })

  it('delivers an event id once and ignores non-event subscription replies', async () => {
    const onEvent = vi.fn()
    renderHook(() => useCampusBiteWebSocket(onEvent))
    await act(async () => {
      await Promise.resolve()
    })

    const socket = FakeWebSocket.instances[0]
    expect(socket).toBeDefined()
    act(() => socket.open())
    act(() => {
      socket.receive(JSON.stringify(event))
      socket.receive(JSON.stringify(event))
      socket.receive(
        JSON.stringify({
          type: 'subscription_rejected',
          scope: 'order',
          entity_id: 41,
        }),
      )
    })

    expect(onEvent).toHaveBeenCalledTimes(1)
    expect(onEvent).toHaveBeenCalledWith(event)
  })
})

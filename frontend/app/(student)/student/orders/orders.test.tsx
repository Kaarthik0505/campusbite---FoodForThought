import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/services/api/client'
import type { OrderPaymentSummary, OrderRead, OrderStatus } from '@/types/api'
import StudentOrderDetailPage from './[orderId]/page'
import StudentOrdersPage from './page'

const harness = vi.hoisted(() => ({
  token: 'student-a-token',
  user: { id: 1, campus_id: 3, restaurant_id: null, role: 'STUDENT' },
  socketStatus: 'disconnected' as 'disconnected' | 'connected',
  onEvent: null as ((event: unknown) => void) | null,
  orderId: '41',
  subscribe: vi.fn(),
  api: {
    list: vi.fn(),
    restaurantsList: vi.fn(),
    get: vi.fn(),
    pickupCredential: vi.fn(),
    paymentHistory: vi.fn(),
    paymentSummary: vi.fn(),
    slotGet: vi.fn(),
  },
}))

vi.mock('next/link', () => ({
  default: ({
    href,
    children,
  }: {
    href: string
    children: ReactNode
  }) => <a href={href}>{children}</a>,
}))

vi.mock('next/navigation', () => ({
  useParams: () => ({ orderId: harness.orderId }),
}))

vi.mock('@/store/useAuthStore', () => ({
  useAuthStore: (
    selector: (state: {
      accessToken: string
      user: typeof harness.user
    }) => unknown,
  ) =>
    selector({
      accessToken: harness.token,
      user: harness.user,
    }),
}))

vi.mock('@/services/websocket/client', () => ({
  useCampusBiteWebSocket: (onEvent: (event: unknown) => void) => {
    harness.onEvent = onEvent
    return {
      status: harness.socketStatus,
      subscribe: harness.subscribe,
    }
  },
}))

vi.mock('@/services/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/services/api/client')>()
  return {
    ...actual,
    ordersApi: {
      ...actual.ordersApi,
      list: harness.api.list,
      get: harness.api.get,
      pickupCredential: harness.api.pickupCredential,
      paymentHistory: harness.api.paymentHistory,
      paymentSummary: harness.api.paymentSummary,
    },
    restaurantsApi: {
      ...actual.restaurantsApi,
      list: harness.api.restaurantsList,
    },
    slotsApi: {
      ...actual.slotsApi,
      get: harness.api.slotGet,
    },
  }
})

const createdAt = '2026-12-21T10:00:00Z'

function makeOrder(status: OrderStatus): OrderRead {
  return {
    id: 41,
    created_at: createdAt,
    updated_at: createdAt,
    batch_id: null,
    slot_id: 7,
    user_id: 1,
    restaurant_id: 2,
    campus_id: 3,
    status,
    payment_status: 'PAID',
    batch_status: null,
    delivery_status: null,
    pickup_point_name: 'North Campus Gate',
    items_subtotal: '120.00',
    direct_item_tax_total: '0.00',
    shared_item_charge_amount: '0.00',
    delivery_fee: '50.00',
    platform_fee: '0.00',
    total_amount: '170.00',
    items: [
      {
        id: 81,
        created_at: createdAt,
        updated_at: createdAt,
        order_id: 41,
        menu_item_id: 9,
        menu_item_name: 'Private paneer bowl',
        quantity: 1,
        special_instructions: null,
        unit_price: '120.00',
        line_total: '120.00',
        direct_tax_amount: '0.00',
        rejected_at: null,
        rejection_reason: null,
        refund_status: null,
      },
    ],
  }
}

function renderWithQueryClient(element: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
    },
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return render(element, { wrapper })
}

describe('student order tracking pages', () => {
  beforeEach(() => {
    harness.token = 'student-a-token'
    harness.user = { id: 1, campus_id: 3, restaurant_id: null, role: 'STUDENT' }
    harness.socketStatus = 'disconnected'
    harness.onEvent = null
    harness.orderId = '41'
    harness.api.list.mockResolvedValue([makeOrder('PREPARING')])
    harness.api.restaurantsList.mockResolvedValue([])
    harness.api.get.mockResolvedValue(makeOrder('PREPARING'))
    harness.api.pickupCredential.mockResolvedValue({
      order_id: 41,
      otp_code: 'A1B2C3D4',
      qr_token: 'private-qr-token-41',
    })
    harness.api.paymentHistory.mockResolvedValue([])
    harness.api.paymentSummary.mockResolvedValue({
      order_id: 41,
      original_payment_amount: '170.00',
      successful_refund_total: '0.00',
      net_paid_amount: '170.00',
    } satisfies OrderPaymentSummary)
    harness.api.slotGet.mockResolvedValue({
      id: 7,
      status: 'LOCKED',
      expires_at: createdAt,
    })
  })

  afterEach(() => {
    cleanup()
    vi.clearAllMocks()
  })

  it('shows loading and empty states, then exposes a retryable list error', async () => {
    let resolveList: ((orders: OrderRead[]) => void) | undefined
    harness.api.list.mockImplementationOnce(
      () =>
        new Promise<OrderRead[]>((resolve) => {
          resolveList = resolve
        }),
    )
    const { unmount } = renderWithQueryClient(<StudentOrdersPage />)
    expect(screen.getByText('Loading your orders...')).toBeInTheDocument()
    await act(async () => resolveList?.([]))
    expect(await screen.findByText('No orders yet')).toBeInTheDocument()
    unmount()

    harness.api.list
      .mockRejectedValueOnce(new Error('network unavailable'))
      .mockResolvedValueOnce([])
    renderWithQueryClient(<StudentOrdersPage />)
    expect(
      await screen.findByText("We couldn't load your orders. Please try again."),
    ).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('No orders yet')).toBeInTheDocument()
  })

  it('refetches authoritative order state when the socket reconnects', async () => {
    harness.api.list
      .mockResolvedValueOnce([makeOrder('PREPARING')])
      .mockResolvedValueOnce([makeOrder('READY')])
    const { rerender } = renderWithQueryClient(<StudentOrdersPage />)
    expect(await screen.findByText('PREPARING')).toBeInTheDocument()

    await act(async () => {
      harness.socketStatus = 'connected'
      rerender(<StudentOrdersPage />)
    })

    await waitFor(() => expect(harness.api.list).toHaveBeenCalledTimes(2))
    expect(await screen.findByText('READY')).toBeInTheDocument()
  })

  it('refetches authoritative order detail when the socket reconnects', async () => {
    harness.api.get
      .mockResolvedValueOnce(makeOrder('PREPARING'))
      .mockResolvedValueOnce(makeOrder('READY'))
    const { rerender } = renderWithQueryClient(<StudentOrderDetailPage />)
    expect(await screen.findAllByText('PREPARING')).not.toHaveLength(0)

    await act(async () => {
      harness.socketStatus = 'connected'
      rerender(<StudentOrderDetailPage />)
    })

    await waitFor(() => expect(harness.api.get).toHaveBeenCalledTimes(2))
    expect(await screen.findAllByText('READY')).not.toHaveLength(0)
  })

  it('shows synchronized simulated fleet progress from the order API', async () => {
    harness.api.get.mockResolvedValue({
      ...makeOrder('DISPATCHED'),
      batch_id: 7,
      batch_status: 'DISPATCHED',
      delivery_status: 'IN_TRANSIT',
      fleet_status: 'IN_TRANSIT',
      route_milestone: 'RESTAURANT_TO_CAMPUS',
      route_progress: 75,
      route_is_schematic: true,
    })

    renderWithQueryClient(<StudentOrderDetailPage />)

    expect(await screen.findByText('RESTAURANT TO CAMPUS')).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'Simulated fleet route progress' }))
      .toHaveAttribute('aria-valuenow', '75')
    expect(screen.getByText(/Simulated route · 75% · schematic locations/)).toBeInTheDocument()
  })

  it.each([
    {
      label: 'no refunds',
      original: '170.00',
      refunded: '0.00',
      net: '170.00',
      attempts: [],
    },
    {
      label: 'multiple successful partial refunds',
      original: '170.00',
      refunded: '45.00',
      net: '125.00',
      attempts: [
        { id: 'refund-a', attempt_type: 'REFUND', status: 'SUCCEEDED', amount: '20.00' },
        { id: 'refund-b', attempt_type: 'REFUND', status: 'SUCCEEDED', amount: '25.00' },
      ],
    },
    {
      label: 'a failed refund followed by a successful retry',
      original: '170.00',
      refunded: '20.00',
      net: '150.00',
      attempts: [
        { id: 'refund-failed', attempt_type: 'REFUND', status: 'FAILED', amount: '20.00' },
        { id: 'refund-retry', attempt_type: 'REFUND', status: 'SUCCEEDED', amount: '20.00' },
      ],
    },
    {
      label: 'a full refund',
      original: '170.00',
      refunded: '170.00',
      net: '0.00',
      attempts: [
        { id: 'refund-full', attempt_type: 'REFUND', status: 'SUCCEEDED', amount: '170.00' },
      ],
    },
  ])('shows authoritative totals after $label', async (scenario) => {
    harness.api.paymentSummary.mockResolvedValue({
      order_id: 41,
      original_payment_amount: scenario.original,
      successful_refund_total: scenario.refunded,
      net_paid_amount: scenario.net,
    } satisfies OrderPaymentSummary)
    harness.api.paymentHistory.mockResolvedValue(
      scenario.attempts.map((attempt) => ({
        ...attempt,
        order_id: 41,
        original_payment_attempt_id: null,
        refund_kind: null,
        completed_at: createdAt,
        created_at: createdAt,
        updated_at: createdAt,
      })),
    )

    renderWithQueryClient(<StudentOrderDetailPage />)

    const charge = await screen.findByText('Original successful charge')
    const refunds = screen.getByText('Cumulative successful refunds')
    const net = screen.getByText('Net amount paid')
    expect(charge.parentElement).toHaveTextContent(scenario.original)
    expect(refunds.parentElement).toHaveTextContent(scenario.refunded)
    expect(net.parentElement).toHaveTextContent(scenario.net)
    if (scenario.label.includes('failed refund')) {
      expect(await screen.findByText('REFUND · FAILED')).toBeInTheDocument()
    }
  })

  it('shows a failed item refund as failed instead of refunded', async () => {
    const failedRefundOrder = makeOrder('CONFIRMED')
    failedRefundOrder.items[0].rejected_at = createdAt
    failedRefundOrder.items[0].rejection_reason = 'Sold out'
    failedRefundOrder.items[0].refund_status = 'FAILED'
    harness.api.get.mockResolvedValue(failedRefundOrder)

    renderWithQueryClient(<StudentOrderDetailPage />)

    expect(
      await screen.findByText('Refund failed · restaurant may retry'),
    ).toBeInTheDocument()
    expect(screen.getByText('Rejected: Sold out')).toBeInTheDocument()
    expect(screen.queryByText('Refund succeeded')).not.toBeInTheDocument()
    expect(screen.queryByText('Full simulated refund recorded.')).not.toBeInTheDocument()
  })

  it('shows a pending item refund distinctly from a successful refund', async () => {
    const pendingRefundOrder = makeOrder('CONFIRMED')
    pendingRefundOrder.items[0].rejected_at = createdAt
    pendingRefundOrder.items[0].rejection_reason = 'Sold out'
    pendingRefundOrder.items[0].refund_status = 'PENDING'
    harness.api.get.mockResolvedValue(pendingRefundOrder)

    renderWithQueryClient(<StudentOrderDetailPage />)

    expect(await screen.findByText('Refund pending')).toBeInTheDocument()
    expect(screen.queryByText('Refund succeeded')).not.toBeInTheDocument()
  })

  it('refreshes item refund status when a retry succeeds', async () => {
    const failedRefundOrder = makeOrder('CONFIRMED')
    failedRefundOrder.items[0].rejected_at = createdAt
    failedRefundOrder.items[0].rejection_reason = 'Sold out'
    failedRefundOrder.items[0].refund_status = 'FAILED'
    const refundedItemOrder = {
      ...failedRefundOrder,
      items: [{ ...failedRefundOrder.items[0], refund_status: 'REFUNDED' }],
    }
    harness.api.get
      .mockResolvedValueOnce(failedRefundOrder)
      .mockResolvedValueOnce(refundedItemOrder)
    harness.api.paymentSummary
      .mockResolvedValueOnce({
        order_id: 41,
        original_payment_amount: '170.00',
        successful_refund_total: '0.00',
        net_paid_amount: '170.00',
      })
      .mockResolvedValueOnce({
        order_id: 41,
        original_payment_amount: '170.00',
        successful_refund_total: '20.00',
        net_paid_amount: '150.00',
      })

    renderWithQueryClient(<StudentOrderDetailPage />)

    expect(
      await screen.findByText('Refund failed · restaurant may retry'),
    ).toBeInTheDocument()
    await act(async () => {
      harness.onEvent?.({ event_type: 'order.item_rejected' })
    })

    expect(await screen.findByText('Refund succeeded')).toBeInTheDocument()
    expect(screen.getByText('Net amount paid').parentElement).toHaveTextContent('150.00')
    expect(screen.queryByText('Refund failed · restaurant may retry')).not.toBeInTheDocument()
  })

  it('fetches and displays credentials only after the order and batch arrive', async () => {
    const dispatchedOrder = {
      ...makeOrder('DISPATCHED'),
      batch_id: 12,
      batch_status: 'DISPATCHED' as const,
    }
    const arrivedOrder = {
      ...makeOrder('ARRIVED'),
      batch_id: 12,
      batch_status: 'ARRIVED' as const,
    }
    harness.api.get
      .mockResolvedValueOnce(dispatchedOrder)
      .mockResolvedValueOnce(arrivedOrder)
    renderWithQueryClient(<StudentOrderDetailPage />)

    expect(await screen.findAllByText('DISPATCHED')).toHaveLength(3)
    expect(harness.api.pickupCredential).not.toHaveBeenCalled()

    act(() => {
      harness.onEvent?.({
        event_id: '00000000-0000-4000-8000-000000000042',
        event_type: 'pickup.available',
        occurred_at: createdAt,
        entity_id: '41',
        payload: { order_id: 41, available_at: createdAt },
      })
    })

    expect(await screen.findByText('A1B2C3D4')).toBeInTheDocument()
    expect(await screen.findByText('private-qr-token-41')).toBeInTheDocument()
    expect(harness.api.pickupCredential).toHaveBeenCalledWith('student-a-token', 41)
  })

  it('does not request or show a credential after the order is collected', async () => {
    harness.api.get.mockResolvedValue({
      ...makeOrder('COLLECTED'),
      batch_id: 12,
      batch_status: 'ARRIVED' as const,
    })
    renderWithQueryClient(<StudentOrderDetailPage />)

    expect(
      await screen.findByText(
        'This order has been collected. Its pickup credential is no longer available.',
      ),
    ).toBeInTheDocument()
    expect(harness.api.pickupCredential).not.toHaveBeenCalled()
    expect(screen.queryByText('A1B2C3D4')).not.toBeInTheDocument()
  })

  it('keeps duplicate event delivery from duplicating order rows', async () => {
    renderWithQueryClient(<StudentOrdersPage />)
    expect(await screen.findByRole('heading', { name: 'Order #41' })).toBeInTheDocument()

    const event = {
      event_id: '00000000-0000-4000-8000-000000000041',
      event_type: 'batch.updated',
      occurred_at: createdAt,
      entity_id: '41',
      payload: { status: 'PREPARING' },
    }
    act(() => {
      harness.onEvent?.(event)
      harness.onEvent?.(event)
    })

    await waitFor(() =>
      expect(screen.getAllByRole('heading', { name: 'Order #41' })).toHaveLength(1),
    )
    expect(harness.api.list).toHaveBeenCalled()
  })

  it('does not render another student order when its API read is rejected', async () => {
    harness.token = 'student-b-token'
    harness.user = { id: 2, campus_id: 5, restaurant_id: null, role: 'STUDENT' }
    harness.socketStatus = 'connected'
    harness.api.get.mockRejectedValue(new ApiError(404, 'Not found'))

    renderWithQueryClient(<StudentOrderDetailPage />)

    expect(
      await screen.findByText("We couldn't find this order in your account."),
    ).toBeInTheDocument()
    expect(screen.queryByText('Private paneer bowl')).not.toBeInTheDocument()
    expect(harness.api.get).toHaveBeenCalledWith('student-b-token', 41)
    await waitFor(() =>
      expect(harness.subscribe).toHaveBeenCalledWith({
        action: 'subscribe',
        scope: 'order',
        entity_id: 41,
      }),
    )
  })
})

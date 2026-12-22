import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { BatchCard } from '@/components/restaurant/BatchCard'
import { BatchDecisionActions } from '@/components/restaurant/BatchDecisionActions'
import { BatchDetail } from '@/components/restaurant/BatchDetail'
import type { BatchDetail as BatchDetailData, BatchQueueItem } from '@/types/api'

vi.mock('next/link', () => ({
  default: ({
    href,
    children,
    ...props
  }: React.AnchorHTMLAttributes<HTMLAnchorElement>) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}))

function renderWithClient(ui: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>)
}

const emptyBatchDetail: BatchDetailData = {
  id: 8,
  created_at: '2025-01-01T00:00:00Z',
  updated_at: '2025-01-01T00:00:00Z',
  slot_id: 3,
  campus_id: 1,
  restaurant_id: 2,
  status: 'SUBMITTED',
  total_delivery_charge: null,
  finalized_at: '2025-01-01T00:00:00Z',
  slot: {
    id: 3,
    status: 'EXPIRED',
    starts_at: '2025-01-01T00:00:00Z',
    expires_at: '2025-01-01T00:45:00Z',
    duration_minutes: 45,
  },
  orders: [],
  preparation_items: [],
}

const batchWithPerOrderFeeSnapshots: BatchDetailData = {
  ...emptyBatchDetail,
  orders: [
    {
      id: 12,
      status: 'CONFIRMED',
      payment_status: 'PAID',
      items_subtotal: '100.00',
      direct_item_tax_total: '0.00',
      shared_item_charge_amount: '0.00',
      delivery_fee: '12.00',
      platform_fee: '5.00',
      total_amount: '117.00',
      created_at: '2025-01-01T00:00:00Z',
      items: [],
    },
  ],
}

const emptyQueueItem: BatchQueueItem = {
  id: emptyBatchDetail.id,
  created_at: emptyBatchDetail.created_at,
  updated_at: emptyBatchDetail.updated_at,
  slot_id: emptyBatchDetail.slot_id,
  campus_id: emptyBatchDetail.campus_id,
  restaurant_id: emptyBatchDetail.restaurant_id,
  status: emptyBatchDetail.status,
  total_delivery_charge: null,
  finalized_at: emptyBatchDetail.finalized_at,
  order_count: 0,
  item_count: 0,
}

describe('empty restaurant batches', () => {
  it('explains why an empty batch cannot be actioned in the queue and detail', () => {
    const { rerender } = renderWithClient(<BatchCard batch={emptyQueueItem} />)

    expect(
      screen.getByText('No fulfillable paid items remain. This batch cannot be actioned.'),
    ).toBeInTheDocument()

    rerender(
      <QueryClientProvider client={new QueryClient()}>
        <BatchDetail batch={emptyBatchDetail} />
      </QueryClientProvider>,
    )
    expect(
      screen.getByText(
        'No fulfillable paid items remain. This batch cannot be acknowledged or advanced.',
      ),
    ).toBeInTheDocument()
  })

  it('does not offer acknowledgement when the batch has no fulfillable items', () => {
    renderWithClient(<BatchDecisionActions batch={emptyBatchDetail} />)

    expect(screen.queryByRole('button', { name: 'Acknowledge batch' })).not.toBeInTheDocument()
  })

  it('does not call a current batch legacy when its per-order fee snapshots exist', () => {
    renderWithClient(<BatchDetail batch={batchWithPerOrderFeeSnapshots} />)

    expect(
      screen.queryByText(/Legacy order snapshots are missing per-order fee or charge details/),
    ).not.toBeInTheDocument()
    expect(screen.getByText(/Delivery fee/)).toHaveTextContent('₹12.00')
    expect(screen.getByText(/Platform fee/)).toHaveTextContent('₹5.00')
  })

  it('shows the legacy fee warning when per-order fee snapshots are absent', () => {
    const legacyBatch = {
      ...batchWithPerOrderFeeSnapshots,
      orders: [
        {
          ...batchWithPerOrderFeeSnapshots.orders[0],
          delivery_fee: null,
        },
      ],
    } as unknown as BatchDetailData
    renderWithClient(<BatchDetail batch={legacyBatch} />)

    expect(
      screen.getByText(/Legacy order snapshots are missing per-order fee or charge details/),
    ).toBeInTheDocument()
  })

  it('shows missing and zero per-order pricing fields distinctly', () => {
    const legacyBatch = {
      ...batchWithPerOrderFeeSnapshots,
      total_delivery_charge: '12.00',
      orders: [
        {
          ...batchWithPerOrderFeeSnapshots.orders[0],
          direct_item_tax_total: null,
          shared_item_charge_amount: '0.00',
          delivery_fee: null,
          platform_fee: '0.00',
        },
      ],
    } as unknown as BatchDetailData
    renderWithClient(<BatchDetail batch={legacyBatch} />)

    expect(
      screen.getByText(/Legacy order snapshots are missing per-order fee or charge details/),
    ).toBeInTheDocument()
    expect(screen.getByText(/Delivery fee/)).toHaveTextContent('Delivery fee Not available')
    expect(screen.getByText(/Item tax/)).toHaveTextContent('Item tax Not available')
    expect(screen.getByText(/Shared charge/)).toHaveTextContent('Shared charge ₹0.00')
    expect(screen.getByText(/Platform fee/)).toHaveTextContent('Platform fee ₹0.00')
  })

  it('shows synchronized assigned vehicle capacity and route progress', () => {
    renderWithClient(
      <BatchDetail
        batch={{
          ...emptyBatchDetail,
          vehicle_name: 'North campus two-wheeler',
          vehicle_type: 'TWO_WHEELER',
          vehicle_capacity: '1-8',
          item_count: 4,
          order_count: 2,
          used_capacity: 6,
          remaining_capacity: 2,
          tracking_status: 'PARTNER_ASSIGNED',
          route_progress: 50,
          route_milestone: 'HUB_TO_RESTAURANT',
          route_is_schematic: true,
        }}
      />,
    )

    expect(screen.getByText(/North campus two-wheeler assigned/)).toBeInTheDocument()
    expect(screen.getByText(/Capacity 1-8 load units · 6 used · 2 remaining · 4 items across 2 orders/))
      .toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'Simulated fleet route progress' }))
      .toHaveAttribute('aria-valuenow', '50')
    expect(screen.getByText(/schematic locations/)).toBeInTheDocument()
  })
})

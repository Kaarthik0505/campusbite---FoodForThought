import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import OperationsDashboardPage from '@/app/(operations)/operations/dashboard/page'
import OperationsDeliveriesPage from '@/app/(operations)/operations/deliveries/page'
import OperationsBatchDetailPage from '@/app/(operations)/operations/batches/[batchId]/page'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'
import { operationsApi } from '@/services/api/operations'
import type {
  OperationsBatch,
  OperationsBatchDetail,
  OperationsOverview,
} from '@/types/api'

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

vi.mock('next/navigation', () => ({
  useParams: () => ({ batchId: '7' }),
  useRouter: () => ({ replace: vi.fn() }),
}))

vi.mock('@/components/common/RoleGuard', () => ({
  RoleGuard: ({ children }: { children: ReactNode }) => <>{children}</>,
}))

vi.mock('@/components/common/BackendHealthBadge', () => ({
  BackendHealthBadge: () => <span>Backend status</span>,
}))

vi.mock('@/store/useAuthStore', () => ({
  useAuthStore: (selector: (state: {
    accessToken: string
    user: { role: string; full_name: string }
    clearSession: () => void
  }) => unknown) =>
    selector({
      accessToken: 'test-token',
      user: { role: 'OPERATIONS', full_name: 'Operations User' },
      clearSession: vi.fn(),
    }),
}))

vi.mock('@/store/useCartStore', () => ({
  useCartStore: (selector: (state: { clearCart: () => void }) => unknown) =>
    selector({ clearCart: vi.fn() }),
}))

vi.mock('@/services/api/operations', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/services/api/operations')>()
  return {
    ...actual,
    operationsApi: {
      ...actual.operationsApi,
      overview: vi.fn(),
      listBatches: vi.fn(),
      getBatch: vi.fn(),
      createAssignment: vi.fn(),
      dispatch: vi.fn(),
      updateAssignmentStatus: vi.fn(),
      verifyPickup: vi.fn(),
      tracking: vi.fn(),
      allocateBatch: vi.fn(),
      assignAllocation: vi.fn(),
      fleetVehicles: vi.fn(),
      fleetPartners: vi.fn(),
      fleetClasses: vi.fn(),
    },
  }
})

function renderWithClient(ui: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return {
    client,
    ...render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>),
  }
}

function makeBatch(id: number, status: OperationsBatch['status']): OperationsBatch {
  return {
    id,
    created_at: '2025-01-01T00:00:00Z',
    updated_at: '2025-01-01T00:00:00Z',
    slot_id: 1,
    campus_id: 1,
    restaurant_id: 1,
    status,
    total_delivery_charge: '10.00',
    finalized_at: '2025-01-01T00:00:00Z',
  }
}

function makeBatchDetail(
  status: OperationsBatchDetail['status'],
  assignmentStatus: OperationsBatchDetail['assignment_status'],
  assigned: boolean,
): OperationsBatchDetail {
  return {
    ...makeBatch(7, status),
    assignment_id: assigned ? 19 : null,
    assignment_status: assignmentStatus,
    partner_name: assigned ? 'Campus Driver' : null,
    partner_phone: assigned ? '+10000000000' : null,
    pickup_point_name: 'Main Gate',
  }
}

describe('operations UI', () => {
  beforeEach(() => {
    vi.mocked(operationsApi.overview).mockReset()
    vi.mocked(operationsApi.listBatches).mockReset()
    vi.mocked(operationsApi.getBatch).mockReset()
    vi.mocked(operationsApi.createAssignment).mockReset()
    vi.mocked(operationsApi.dispatch).mockReset()
    vi.mocked(operationsApi.updateAssignmentStatus).mockReset()
    vi.mocked(operationsApi.verifyPickup).mockReset()
    vi.mocked(operationsApi.tracking).mockReset()
    vi.mocked(operationsApi.allocateBatch).mockReset()
    vi.mocked(operationsApi.assignAllocation).mockReset()
    vi.mocked(operationsApi.fleetVehicles).mockReset()
    vi.mocked(operationsApi.fleetPartners).mockReset()
    vi.mocked(operationsApi.fleetClasses).mockReset()
    vi.mocked(operationsApi.fleetVehicles).mockResolvedValue([])
    vi.mocked(operationsApi.fleetPartners).mockResolvedValue([])
    vi.mocked(operationsApi.fleetClasses).mockResolvedValue([])
    vi.mocked(operationsApi.tracking).mockResolvedValue({
      id: 22,
      created_at: '2025-01-01T00:00:00Z',
      updated_at: '2025-01-01T00:00:00Z',
      batch_id: 7,
      vehicle_id: null,
      partner_id: null,
      status: 'PARTNER_ASSIGNED',
      allocation_status: 'ALLOCATED',
      allocation_reason: null,
      item_count: 2,
      order_count: 1,
      order_items: [],
      hub_latitude: null,
      hub_longitude: null,
      pickup_latitude: null,
      pickup_longitude: null,
      destination_latitude: null,
      destination_longitude: null,
      current_latitude: null,
      current_longitude: null,
      route_waypoints: null,
      route_progress: 0,
      used_capacity: 2,
      remaining_capacity: 3,
      route_milestone: 'AT_HUB',
      last_location_update_at: null,
    })
  })

  it('renders the operations overview in the Swiggy-styled dashboard layout', async () => {
    const overview: OperationsOverview = {
      campus_count: 2,
      batch_count: 6,
      batch_status_counts: { READY: 2, DISPATCHED: 1 },
      assignment_count: 3,
      assignment_status_counts: { ASSIGNED: 2, IN_TRANSIT: 1 },
      order_count: 18,
      order_status_counts: { PAID: 8, DISPATCHED: 4 },
    }
    vi.mocked(operationsApi.overview).mockResolvedValue(overview)

    renderWithClient(<OperationsDashboardPage />)

    expect(await screen.findByRole('heading', { name: 'Operations dashboard' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'At a glance' })).toBeInTheDocument()
    expect(screen.getByText('6')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Batch status' })).toBeInTheDocument()
    expect(screen.getByText('DISPATCHED')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Assignment status' })).toBeInTheDocument()
    expect(screen.getByText('IN TRANSIT')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'View batch queue' })).toHaveAttribute(
      'href',
      '/operations/batches',
    )
  })

  it('shows only active statuses in the deliveries queue', async () => {
    vi.mocked(operationsApi.listBatches).mockResolvedValue([
      makeBatch(1, 'ASSIGNED'),
      makeBatch(2, 'DISPATCHED'),
      makeBatch(3, 'ARRIVED'),
      makeBatch(4, 'COMPLETED'),
      makeBatch(5, 'READY'),
    ])

    renderWithClient(<OperationsDeliveriesPage />)

    expect(await screen.findByRole('heading', { name: 'Active deliveries' })).toBeInTheDocument()
    expect(screen.getByText('Batch 1')).toBeInTheDocument()
    expect(screen.getByText('Batch 2')).toBeInTheDocument()
    expect(screen.getByText('Batch 3')).toBeInTheDocument()
    expect(screen.queryByText('Batch 4')).not.toBeInTheDocument()
    expect(screen.queryByText('Batch 5')).not.toBeInTheDocument()
  })

  it('provides operations navigation links', () => {
    renderWithClient(
      <WorkspaceShell role="OPERATIONS">
        <p>Operations content</p>
      </WorkspaceShell>,
    )

    expect(screen.getByRole('link', { name: 'Batches' })).toHaveAttribute(
      'href',
      '/operations/batches',
    )
    expect(screen.getByRole('link', { name: 'Deliveries' })).toHaveAttribute(
      'href',
      '/operations/deliveries',
    )
  })

  it('shows fleet allocation failure and supports retry', async () => {
    vi.mocked(operationsApi.getBatch).mockResolvedValue({
      ...makeBatchDetail('READY', null, false),
      tracking_status: 'ALLOCATION_FAILED',
      allocation_status: 'FAILED',
      allocation_reason: 'No available vehicle can carry the required item count',
      item_count: 35,
      order_count: 1,
      order_items: [],
      hub_latitude: null,
      hub_longitude: null,
    })
    vi.mocked(operationsApi.tracking).mockResolvedValue({
      id: 22,
      created_at: '2025-01-01T00:00:00Z',
      updated_at: '2025-01-01T00:00:00Z',
      batch_id: 7,
      vehicle_id: null,
      partner_id: null,
      status: 'ALLOCATION_FAILED',
      allocation_status: 'FAILED',
      allocation_reason: 'No available vehicle can carry the required item count',
      item_count: 35,
      order_count: 1,
      order_items: [],
      hub_latitude: null,
      hub_longitude: null,
      pickup_latitude: null,
      pickup_longitude: null,
      destination_latitude: null,
      destination_longitude: null,
      current_latitude: null,
      current_longitude: null,
      route_waypoints: null,
      route_progress: 0,
      used_capacity: 35,
      remaining_capacity: 0,
      route_milestone: 'AT_HUB',
      last_location_update_at: null,
    })
    vi.mocked(operationsApi.allocateBatch).mockResolvedValue({
      batch_id: 7,
      item_count: 35,
      allocation_status: 'FAILED',
      tracking_status: 'ALLOCATION_FAILED',
      allocation_reason: 'No available vehicle can carry the required item count',
      vehicle_id: null,
      partner_id: null,
      used_capacity: 35,
      remaining_capacity: 0,
    })

    renderWithClient(<OperationsBatchDetailPage />)

    expect(await screen.findByText('Allocation failed')).toBeInTheDocument()
    expect(
      screen.getByText('No available vehicle can carry the required item count'),
    ).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Retry allocation' }))
    await waitFor(() => {
      expect(operationsApi.allocateBatch).toHaveBeenCalledWith('test-token', 7)
    })
  })

  it('shows the selected partner and vehicle and assigns only after confirmation', async () => {
    vi.mocked(operationsApi.getBatch).mockResolvedValue({
      ...makeBatchDetail('READY', null, false),
      partner_name: 'Campus Bike Partner',
      partner_phone: '+910000000001',
      vehicle_id: 11,
      vehicle_name: 'North Campus Campus Bike 1',
      vehicle_type: 'BIKE',
      vehicle_capacity: '1-5',
      item_count: 3,
      allocation_status: 'PENDING',
      tracking_status: 'PARTNER_ASSIGNED',
    })
    vi.mocked(operationsApi.assignAllocation).mockResolvedValue({
      batch_id: 7,
      item_count: 3,
      allocation_status: 'ALLOCATED',
      tracking_status: 'PARTNER_ASSIGNED',
      allocation_reason: null,
      vehicle_id: 11,
      partner_id: 21,
      used_capacity: 3,
      remaining_capacity: 2,
    })

    renderWithClient(<OperationsBatchDetailPage />)

    expect(await screen.findByText('Suggested partner: Campus Bike Partner')).toBeInTheDocument()
    expect(screen.getByText('+910000000001')).toBeInTheDocument()
    expect(screen.getByText(/Suggested vehicle:/)).toHaveTextContent('North Campus Campus Bike 1')
    expect(operationsApi.assignAllocation).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: 'Assign partner' }))

    await waitFor(() => {
      expect(operationsApi.assignAllocation).toHaveBeenCalledWith('test-token', 7)
    })
  })

  it('offers dispatch after a ready batch has been assigned', async () => {
    vi.mocked(operationsApi.getBatch).mockResolvedValue(
      makeBatchDetail('ASSIGNED', 'ASSIGNED', true),
    )
    vi.mocked(operationsApi.dispatch).mockResolvedValue(
      makeBatchDetail('DISPATCHED', 'PICKED_UP', true),
    )

    renderWithClient(<OperationsBatchDetailPage />)
    fireEvent.click(await screen.findByRole('button', { name: 'Dispatch' }))

    await waitFor(() => {
      expect(operationsApi.dispatch).toHaveBeenCalledWith('test-token', 7)
    })
  })

  it('offers the in-transit action only after pickup and submits that transition', async () => {
    vi.mocked(operationsApi.getBatch).mockResolvedValue(
      makeBatchDetail('DISPATCHED', 'PICKED_UP', true),
    )
    vi.mocked(operationsApi.updateAssignmentStatus).mockResolvedValue({
      id: 19,
      batch_id: 7,
      partner_name: 'Campus Driver',
      partner_phone: '+10000000000',
      status: 'IN_TRANSIT',
      assigned_at: '2025-01-01T00:00:00Z',
      dispatched_at: '2025-01-01T00:00:00Z',
      arrived_at: null,
      created_at: '2025-01-01T00:00:00Z',
      updated_at: '2025-01-01T00:00:00Z',
    })

    renderWithClient(<OperationsBatchDetailPage />)
    fireEvent.click(await screen.findByRole('button', { name: 'Mark in transit' }))

    await waitFor(() => {
      expect(operationsApi.updateAssignmentStatus).toHaveBeenCalledWith(
        'test-token',
        7,
        { status: 'IN_TRANSIT' },
      )
    })
  })

  it('rejects pickup verification when both credential types are supplied', async () => {
    vi.mocked(operationsApi.getBatch).mockResolvedValue(
      makeBatchDetail('ARRIVED', 'ARRIVED', true),
    )

    renderWithClient(<OperationsBatchDetailPage />)
    fireEvent.change(await screen.findByPlaceholderText('Order ID'), {
      target: { value: '42' },
    })
    fireEvent.change(screen.getByPlaceholderText('OTP'), {
      target: { value: '123456' },
    })
    fireEvent.change(screen.getByPlaceholderText('QR token'), {
      target: { value: 'qr-secret' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Verify pickup' }))

    expect(
      await screen.findByText('Provide exactly one OTP or QR credential.'),
    ).toBeInTheDocument()
    expect(operationsApi.verifyPickup).not.toHaveBeenCalled()
  })
})

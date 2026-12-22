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
  DeliveryTracking,
  FleetManifestRead,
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
      dispatch: vi.fn(),
      updateAssignmentStatus: vi.fn(),
      verifyPickup: vi.fn(),
      tracking: vi.fn(),
      fleetManifest: vi.fn(),
      assignAllocation: vi.fn(),
      fleetVehicles: vi.fn(),
      fleetCampuses: vi.fn(),
      fleetMenuItems: vi.fn(),
      fleetClasses: vi.fn(),
      createFleetClass: vi.fn(),
      createFleetVehicle: vi.fn(),
      updateFleetClass: vi.fn(),
      updateFleetVehicle: vi.fn(),
      updateMenuItemLoad: vi.fn(),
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
    vehicle_id: assigned ? 11 : null,
    vehicle_name: assigned ? 'Campus Vehicle' : null,
    vehicle_type: assigned ? 'TWO_WHEELER' : null,
    route_is_schematic: true,
    pickup_point_name: 'Main Gate',
  }
}

function makeTracking(status: DeliveryTracking['status']): DeliveryTracking {
  return {
    id: 22,
    created_at: '2025-01-01T00:00:00Z',
    updated_at: '2025-01-01T00:00:00Z',
    batch_id: 7,
    vehicle_id: 11,
    partner_id: null,
    status,
    allocation_status: 'ALLOCATED',
    allocation_reason: null,
    item_count: 2,
    order_count: 1,
    order_items: [],
    hub_latitude: '0',
    hub_longitude: '0',
    pickup_latitude: '0',
    pickup_longitude: '1',
    destination_latitude: '1',
    destination_longitude: '1',
    current_latitude: '0',
    current_longitude: '0',
    route_waypoints: [],
    route_progress: 0,
    used_capacity: 2,
    remaining_capacity: 3,
    route_milestone: 'AT_HUB',
    route_is_schematic: true,
    last_location_update_at: null,
  }
}

describe('operations UI', () => {
  beforeEach(() => {
    vi.mocked(operationsApi.overview).mockReset()
    vi.mocked(operationsApi.listBatches).mockReset()
    vi.mocked(operationsApi.getBatch).mockReset()
    vi.mocked(operationsApi.dispatch).mockReset()
    vi.mocked(operationsApi.updateAssignmentStatus).mockReset()
    vi.mocked(operationsApi.verifyPickup).mockReset()
    vi.mocked(operationsApi.tracking).mockReset()
    vi.mocked(operationsApi.fleetManifest).mockReset()
    vi.mocked(operationsApi.assignAllocation).mockReset()
    vi.mocked(operationsApi.fleetVehicles).mockReset()
    vi.mocked(operationsApi.fleetCampuses).mockReset()
    vi.mocked(operationsApi.fleetMenuItems).mockReset()
    vi.mocked(operationsApi.fleetClasses).mockReset()
    vi.mocked(operationsApi.createFleetClass).mockReset()
    vi.mocked(operationsApi.createFleetVehicle).mockReset()
    vi.mocked(operationsApi.updateFleetClass).mockReset()
    vi.mocked(operationsApi.updateFleetVehicle).mockReset()
    vi.mocked(operationsApi.updateMenuItemLoad).mockReset()
    vi.mocked(operationsApi.fleetVehicles).mockResolvedValue([])
    vi.mocked(operationsApi.fleetCampuses).mockResolvedValue([])
    vi.mocked(operationsApi.fleetMenuItems).mockResolvedValue([])
    vi.mocked(operationsApi.fleetClasses).mockResolvedValue([])
    vi.mocked(operationsApi.tracking).mockResolvedValue(makeTracking('PARTNER_ASSIGNED'))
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

  it('shows the no-fit reason and does not offer assignment', async () => {
    vi.mocked(operationsApi.getBatch).mockResolvedValue(makeBatchDetail('READY', null, false))
    vi.mocked(operationsApi.fleetManifest).mockResolvedValue({
      batch_id: 7,
      status: 'READY',
      capacity_unit: 'load unit',
      order_count: 1,
      item_count: 3,
      used_capacity: 35,
      aggregate_items: [],
      orders: [],
      available_vehicles: [],
      recommended_vehicle_id: null,
      recommendation_reason: 'No configured vehicle can carry this batch’s required load',
      route_is_schematic: true,
      hub_latitude: '0',
      hub_longitude: '0',
      pickup_latitude: '0',
      pickup_longitude: '1',
      destination_latitude: '1',
      destination_longitude: '1',
      route_waypoints: [],
    })

    renderWithClient(<OperationsBatchDetailPage />)

    expect(
      await screen.findByText('No configured vehicle can carry this batch’s required load'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Assign vehicle' })).not.toBeInTheDocument()
    expect(operationsApi.assignAllocation).not.toHaveBeenCalled()
  })

  it('renders the committed three-point route and its current simulated stage', async () => {
    vi.mocked(operationsApi.getBatch).mockResolvedValue(
      makeBatchDetail('ASSIGNED', 'ASSIGNED', true),
    )
    const tracking = makeTracking('PARTNER_ASSIGNED')
    tracking.route_milestone = 'HUB_TO_RESTAURANT'
    tracking.route_progress = 40
    tracking.route_waypoints = [
      { latitude: 0, longitude: 0 },
      { latitude: 0, longitude: 1 },
      { latitude: 1, longitude: 1 },
    ]
    tracking.current_latitude = '0.5'
    tracking.current_longitude = '0.5'
    vi.mocked(operationsApi.tracking).mockResolvedValue(tracking)

    renderWithClient(<OperationsBatchDetailPage />)

    expect(await screen.findByLabelText('Simulated vehicle route')).toBeInTheDocument()
    expect(screen.getByText('Operations hub')).toBeInTheDocument()
    expect(screen.getByText('Restaurant')).toBeInTheDocument()
    expect(screen.getByText('Campus pickup')).toBeInTheDocument()
    expect(screen.getByText('Route stage: HUB TO RESTAURANT')).toBeInTheDocument()
    expect(screen.getByText('Progress: 40%')).toBeInTheDocument()
    expect(screen.getByText(/Simulated route only · no live GPS or road routing/)).toBeInTheDocument()
  })

  it('explains when persisted route locations are unavailable', async () => {
    vi.mocked(operationsApi.getBatch).mockResolvedValue(
      makeBatchDetail('ASSIGNED', 'ASSIGNED', true),
    )
    const tracking = makeTracking('PARTNER_ASSIGNED')
    tracking.route_waypoints = []
    tracking.hub_latitude = null
    tracking.hub_longitude = null
    tracking.pickup_latitude = null
    tracking.pickup_longitude = null
    tracking.destination_latitude = null
    tracking.destination_longitude = null
    vi.mocked(operationsApi.tracking).mockResolvedValue(tracking)

    renderWithClient(<OperationsBatchDetailPage />)

    expect(await screen.findByText('Route locations are not available yet.')).toBeInTheDocument()
  })

  it('shows loading and empty route states without inventing a vehicle', async () => {
    vi.mocked(operationsApi.getBatch).mockResolvedValue(
      makeBatchDetail('ASSIGNED', 'ASSIGNED', true),
    )
    let resolveTracking: (tracking: DeliveryTracking) => void = () => {}
    vi.mocked(operationsApi.tracking).mockReturnValue(
      new Promise<DeliveryTracking>((resolve) => {
        resolveTracking = resolve
      }),
    )

    const { unmount } = renderWithClient(<OperationsBatchDetailPage />)

    expect(await screen.findByText('Loading committed fleet tracking…')).toBeInTheDocument()
    unmount()
    resolveTracking(makeTracking('PARTNER_ASSIGNED'))

    vi.mocked(operationsApi.getBatch).mockResolvedValue(
      makeBatchDetail('READY', null, false),
    )
    vi.mocked(operationsApi.fleetManifest).mockResolvedValue({
      batch_id: 7,
      status: 'READY',
      capacity_unit: 'load unit',
      order_count: 1,
      item_count: 3,
      used_capacity: 3,
      aggregate_items: [],
      orders: [],
      available_vehicles: [],
      recommended_vehicle_id: null,
      recommendation_reason: 'No compatible vehicle is currently available',
      route_is_schematic: true,
      hub_latitude: '0',
      hub_longitude: '0',
      pickup_latitude: '0',
      pickup_longitude: '1',
      destination_latitude: '1',
      destination_longitude: '1',
      route_waypoints: [],
    })

    renderWithClient(<OperationsBatchDetailPage />)

    expect(await screen.findByText('No fleet vehicle is assigned to this batch.'))
      .toBeInTheDocument()
    expect(screen.queryByLabelText('Simulated vehicle route')).not.toBeInTheDocument()
  })

  it.each([
    ['AT_HUB', 'AT HUB'],
    ['HUB_TO_RESTAURANT', 'HUB TO RESTAURANT'],
    ['AT_RESTAURANT', 'AT RESTAURANT'],
    ['RESTAURANT_TO_CAMPUS', 'RESTAURANT TO CAMPUS'],
    ['AT_CAMPUS', 'AT CAMPUS'],
  ] as const)('shows persisted route milestone %s', async (milestone, label) => {
    vi.mocked(operationsApi.getBatch).mockResolvedValue(
      makeBatchDetail('ASSIGNED', 'ASSIGNED', true),
    )
    const tracking = makeTracking('PARTNER_ASSIGNED')
    tracking.route_milestone = milestone
    vi.mocked(operationsApi.tracking).mockResolvedValue(tracking)

    renderWithClient(<OperationsBatchDetailPage />)

    expect(await screen.findByText(`Route stage: ${label}`)).toBeInTheDocument()
  })

  it('shows an explicit tracking error when the authoritative read fails', async () => {
    vi.mocked(operationsApi.getBatch).mockResolvedValue(
      makeBatchDetail('ASSIGNED', 'ASSIGNED', true),
    )
    vi.mocked(operationsApi.tracking).mockRejectedValue(new Error('Tracking unavailable'))

    renderWithClient(<OperationsBatchDetailPage />)

    expect(await screen.findByText('Fleet tracking could not be loaded or refreshed.'))
      .toBeInTheDocument()
  })

  it('requires an operator-selected vehicle and assigns by vehicle id', async () => {
    vi.mocked(operationsApi.getBatch).mockResolvedValue(makeBatchDetail('READY', null, false))
    const manifest: FleetManifestRead = {
      batch_id: 7,
      status: 'READY',
      capacity_unit: 'load unit',
      order_count: 1,
      item_count: 3,
      used_capacity: 3,
      aggregate_items: [],
      orders: [],
      available_vehicles: [
        {
          id: 11,
          code: 'VEHICLE-11',
          name: 'Recommended vehicle',
          vehicle_type: 'TWO_WHEELER',
          min_item_capacity: 1,
          max_item_capacity: 5,
          used_capacity: 3,
          remaining_capacity: 2,
        },
        {
          id: 12,
          code: 'VEHICLE-12',
          name: 'Second vehicle',
          vehicle_type: 'MINI_TRUCK',
          min_item_capacity: 2,
          max_item_capacity: 10,
          used_capacity: 3,
          remaining_capacity: 7,
        },
      ],
      recommended_vehicle_id: 11,
      recommendation_reason: null,
      route_is_schematic: true,
      hub_latitude: '0',
      hub_longitude: '0',
      pickup_latitude: '0',
      pickup_longitude: '1',
      destination_latitude: '1',
      destination_longitude: '1',
      route_waypoints: [],
    }
    vi.mocked(operationsApi.fleetManifest).mockResolvedValue(manifest)
    vi.mocked(operationsApi.assignAllocation).mockResolvedValue({
      id: 22,
      created_at: '2025-01-01T00:00:00Z',
      updated_at: '2025-01-01T00:00:00Z',
      batch_id: 7,
      vehicle_id: 12,
      partner_id: null,
      status: 'PARTNER_ASSIGNED',
      allocation_status: 'ALLOCATED',
      allocation_reason: null,
      item_count: 3,
      order_count: 1,
      order_items: [],
      hub_latitude: '0',
      hub_longitude: '0',
      pickup_latitude: '0',
      pickup_longitude: '1',
      destination_latitude: '1',
      destination_longitude: '1',
      current_latitude: '0',
      current_longitude: '0',
      route_waypoints: [],
      route_progress: 0,
      used_capacity: 3,
      remaining_capacity: 7,
      route_milestone: 'AT_HUB',
      route_is_schematic: true,
      last_location_update_at: null,
    })

    renderWithClient(<OperationsBatchDetailPage />)

    expect(await screen.findByText(/Recommended vehicle/)).toBeInTheDocument()
    expect(screen.getByText(/Second vehicle/)).toBeInTheDocument()
    expect(operationsApi.assignAllocation).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('radio', { name: /Second vehicle/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Assign vehicle' }))

    await waitFor(() => {
      expect(operationsApi.assignAllocation).toHaveBeenCalledWith('test-token', 7, 12)
    })
  })

  it('offers dispatch after a ready batch has been assigned', async () => {
    vi.mocked(operationsApi.getBatch).mockResolvedValue(
      makeBatchDetail('ASSIGNED', 'ASSIGNED', true),
    )
    vi.mocked(operationsApi.tracking).mockResolvedValue(
      makeTracking('AWAITING_PICKUP'),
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
    vi.mocked(operationsApi.tracking).mockResolvedValue(
      makeTracking('AWAITING_PICKUP'),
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

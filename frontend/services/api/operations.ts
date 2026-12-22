import { apiRequest } from '@/services/api/client'
import type {
  DeliveryAssignmentRead,
  OperationsBatch,
  OperationsBatchDetail,
  OperationsOverview,
  PickupRecordRead,
  FleetVehicle,
  MenuItemRead,
  FleetManifestRead,
  FleetClassConfig,
  FleetMenuItemRead,
  FleetCampusRead,
  DeliveryTracking,
} from '@/types/api'

export type BatchStatusFilter = 'ALL' | string

export const operationsQueryKeys = {
  overview: ['operations', 'overview'] as const,
  batches: (status: BatchStatusFilter, page: number) =>
    ['operations', 'batches', { status, page }] as const,
  batch: (batchId: number) => ['operations', 'batch', batchId] as const,
}

export type OperationsBatchFilters = {
  status?: BatchStatusFilter
  page?: number
  pageSize?: number
}

export type UpdateAssignmentStatusRequest = {
  status: 'IN_TRANSIT'
}

export type VerifyPickupRequest = {
  otp_code?: string
  qr_token?: string
}

export const operationsApi = {
  overview: (accessToken: string) =>
    apiRequest<OperationsOverview>('/operations/overview', {}, accessToken),

  listBatches: (
    accessToken: string,
    { status, page = 1, pageSize = 20 }: OperationsBatchFilters
  ) => {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    })
    if (status && status !== 'ALL') params.set('status', status)
    return apiRequest<OperationsBatch[]>(
      `/operations/batches?${params.toString()}`,
      {},
      accessToken,
    )
  },

  getBatch: (accessToken: string, batchId: number) =>
    apiRequest<OperationsBatchDetail>(
      `/operations/batches/${batchId}`,
      {},
      accessToken,
    ),

  updateAssignmentStatus: (accessToken: string, batchId: number, body: UpdateAssignmentStatusRequest) =>
    apiRequest<DeliveryAssignmentRead>(
      `/operations/batches/${batchId}/assignment/status`,
      { method: 'PATCH', body: JSON.stringify(body) },
      accessToken,
    ),

  dispatch: (accessToken: string, batchId: number) =>
    apiRequest<OperationsBatchDetail>(
      `/operations/batches/${batchId}/dispatch`,
      { method: 'POST' },
      accessToken,
    ),

  arrival: (accessToken: string, batchId: number) =>
    apiRequest<OperationsBatchDetail>(
      `/operations/batches/${batchId}/arrival`,
      { method: 'POST' },
      accessToken,
    ),

  verifyPickup: (accessToken: string, orderId: number, body: VerifyPickupRequest) =>
    apiRequest<PickupRecordRead>(
      `/operations/orders/${orderId}/pickup/verify`,
      { method: 'POST', body: JSON.stringify(body) },
      accessToken,
    ),

  fleetVehicles: (accessToken: string, campusId?: number) => {
    const params = new URLSearchParams()
    if (campusId != null) params.set('campus_id', String(campusId))
    const suffix = params.size > 0 ? `?${params.toString()}` : ''
    return apiRequest<FleetVehicle[]>(
      `/operations/fleet/vehicles${suffix}`,
      {},
      accessToken,
    )
  },

  fleetCampuses: (accessToken: string) =>
    apiRequest<FleetCampusRead[]>('/operations/fleet/campuses', {}, accessToken),

  fleetClasses: (accessToken: string) =>
    apiRequest<FleetClassConfig[]>('/operations/fleet/classes', {}, accessToken),

  createFleetClass: (
    accessToken: string,
    body: {
      vehicle_type: FleetClassConfig['vehicle_type']
      maximum_fleet_count: number
      minimum_vehicle_capacity: number
      maximum_vehicle_capacity: number
    },
  ) =>
    apiRequest<FleetClassConfig>(
      '/operations/fleet/classes',
      { method: 'POST', body: JSON.stringify(body) },
      accessToken,
    ),

  fleetMenuItems: (accessToken: string) =>
    apiRequest<FleetMenuItemRead[]>('/operations/fleet/menu-items', {}, accessToken),

  createFleetVehicle: (
    accessToken: string,
    body: {
      code: string
      name: string
      vehicle_type: FleetVehicle['vehicle_type']
      campus_id: number
      min_item_capacity: number
      max_item_capacity: number
    },
  ) =>
    apiRequest<FleetVehicle>(
      '/operations/fleet/vehicles',
      { method: 'POST', body: JSON.stringify(body) },
      accessToken,
    ),

  updateFleetClass: (
    accessToken: string,
    vehicleType: FleetClassConfig['vehicle_type'],
    body: {
      maximum_fleet_count: number
      minimum_vehicle_capacity: number
      maximum_vehicle_capacity: number
    },
  ) =>
    apiRequest<FleetClassConfig>(
      `/operations/fleet/classes/${vehicleType}`,
      { method: 'PATCH', body: JSON.stringify(body) },
      accessToken,
    ),

  updateFleetVehicle: (
    accessToken: string,
    vehicleId: number,
    body: { min_item_capacity?: number; max_item_capacity?: number; is_active?: boolean; is_operational?: boolean },
  ) =>
    apiRequest<FleetVehicle>(
      `/operations/fleet/vehicles/${vehicleId}`,
      { method: 'PATCH', body: JSON.stringify(body) },
      accessToken,
    ),

  updateMenuItemLoad: (accessToken: string, menuItemId: number, load_units: number) =>
    apiRequest<MenuItemRead>(
      `/operations/menu-items/${menuItemId}/load`,
      { method: 'PATCH', body: JSON.stringify({ load_units }) },
      accessToken,
    ),

  fleetManifest: (accessToken: string, batchId: number) =>
    apiRequest<FleetManifestRead>(
      `/operations/batches/${batchId}/fleet-manifest`,
      {},
      accessToken,
    ),

  assignAllocation: (accessToken: string, batchId: number, vehicleId: number) =>
    apiRequest<DeliveryTracking>(
      `/operations/batches/${batchId}/allocation/assign`,
      { method: 'POST', body: JSON.stringify({ vehicle_id: vehicleId }) },
      accessToken,
    ),

  tracking: (accessToken: string, batchId: number) =>
    apiRequest<DeliveryTracking>(
      `/operations/batches/${batchId}/tracking`,
      {},
      accessToken,
    ),

  advanceTracking: (accessToken: string, batchId: number) =>
    apiRequest<DeliveryTracking>(
      `/operations/batches/${batchId}/tracking/advance`,
      { method: 'POST' },
      accessToken,
    ),
}

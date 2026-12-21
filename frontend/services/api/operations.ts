import { apiRequest } from '@/services/api/client'
import type {
  DeliveryAssignmentRead,
  OperationsBatch,
  OperationsBatchDetail,
  OperationsOverview,
  PickupRecordRead,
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

export type CreateAssignmentRequest = {
  partner_name: string
  partner_phone: string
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

  createAssignment: (accessToken: string, batchId: number, body: CreateAssignmentRequest) =>
    apiRequest<DeliveryAssignmentRead>(
      `/operations/batches/${batchId}/assignment`,
      { method: 'POST', body: JSON.stringify(body) },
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
}

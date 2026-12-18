import { apiRequest } from '@/services/api/client'
import type {
  BatchDetail,
  BatchQueuePage,
  BatchStatus,
  RestaurantOverview,
} from '@/types/api'

export const restaurantQueryKeys = {
  overview: ['restaurant', 'overview'] as const,
  batches: (status: BatchStatus | 'ALL', page: number) =>
    ['restaurant', 'batches', { status, page }] as const,
  batch: (batchId: number) => ['restaurant', 'batch', batchId] as const,
}

export type BatchQueueFilters = {
  status?: BatchStatus
  page?: number
  pageSize?: number
}

export const restaurantApi = {
  overview: (accessToken: string) =>
    apiRequest<RestaurantOverview>('/restaurant/overview', {}, accessToken),

  listBatches: (accessToken: string, { status, page = 1, pageSize = 10 }: BatchQueueFilters) => {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    })
    if (status) params.set('status', status)
    return apiRequest<BatchQueuePage>(
      `/restaurant/batches?${params.toString()}`,
      {},
      accessToken,
    )
  },

  getBatch: (accessToken: string, batchId: number) =>
    apiRequest<BatchDetail>(`/restaurant/batches/${batchId}`, {}, accessToken),

  acceptBatch: (accessToken: string, batchId: number) =>
    apiRequest<BatchDetail>(
      `/restaurant/batches/${batchId}/accept`,
      { method: 'POST' },
      accessToken,
    ),

  startPreparation: (accessToken: string, batchId: number) =>
    apiRequest<BatchDetail>(
      `/restaurant/batches/${batchId}/preparation`,
      { method: 'PATCH', body: JSON.stringify({ status: 'PREPARING' }) },
      accessToken,
    ),

  markReady: (accessToken: string, batchId: number) =>
    apiRequest<BatchDetail>(
      `/restaurant/batches/${batchId}/ready`,
      { method: 'POST' },
      accessToken,
    ),

  rejectItems: (
    accessToken: string,
    batchId: number,
    orderId: number,
    {
      itemIds,
      reason,
      idempotencyKey,
    }: { itemIds: number[]; reason: string; idempotencyKey: string },
  ) =>
    apiRequest<BatchDetail>(
      `/restaurant/batches/${batchId}/orders/${orderId}/items/reject`,
      {
        method: 'POST',
        headers: { 'Idempotency-Key': idempotencyKey },
        body: JSON.stringify({ item_ids: itemIds, reason }),
      },
      accessToken,
    ),
}

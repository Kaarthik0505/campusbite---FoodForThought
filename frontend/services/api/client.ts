import type { QueryClient } from '@tanstack/react-query'
import type {
  HealthResponse,
  LoginRequest,
  MenuItemRead,
  OrderCancellationRead,
  OrderPaymentSummary,
  PaymentActionRead,
  PaymentAttemptRead,
  OrderCreateRequest,
  OrderRead,
  OrderStatus,
  PickupCredentialRead,
  RestaurantRead,
  SlotCreateRequest,
  SlotRead,
  TokenResponse,
  UserRead,
  WebSocketTicketResponse,
  BatchStatus,
  DeliveryAssignmentRead,
  OperationsBatchRead,
  OperationsOverview,
  StudentRewardsRead,
} from '@/types/api'

export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown

  constructor(status: number, detail: unknown) {
    super(typeof detail === 'string' ? detail : `Request failed with status ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

function apiBaseUrl(): string {
  if (typeof window === 'undefined') {
    return process.env.INTERNAL_API_URL ?? 'http://localhost:8000/api/v1'
  }
  return process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000/api/v1'
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
  accessToken?: string | null,
): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json')
  if (init.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)

  const response = await fetch(`${apiBaseUrl()}${path}`, {
    ...init,
    headers,
    cache: 'no-store',
  })
  const body: unknown = await response.json().catch(() => undefined)
  if (!response.ok) {
    const detail =
      typeof body === 'object' && body !== null && 'detail' in body
        ? body.detail
        : response.statusText
    throw new ApiError(response.status, detail)
  }
  return body as T
}

export const authApi = {
  login: (credentials: LoginRequest) =>
    apiRequest<TokenResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(credentials),
    }),
  me: (accessToken: string) => apiRequest<UserRead>('/auth/me', {}, accessToken),
  websocketTicket: (accessToken: string) =>
    apiRequest<WebSocketTicketResponse>(
      '/auth/ws-ticket',
      { method: 'POST' },
      accessToken,
    ),
}

export const authQueryKeys = {
  currentUser: ['auth', 'me'] as const,
}

export const authQueries = {
  currentUser: (accessToken: string) => ({
    queryKey: authQueryKeys.currentUser,
    queryFn: () => authApi.me(accessToken),
    enabled: Boolean(accessToken),
  }),
}

export const restaurantsApi = {
  list: (accessToken: string) =>
    apiRequest<RestaurantRead[]>('/restaurants', {}, accessToken),
  get: (accessToken: string, restaurantId: number) =>
    apiRequest<RestaurantRead>(`/restaurants/${restaurantId}`, {}, accessToken),
  menu: (accessToken: string, restaurantId: number) =>
    apiRequest<MenuItemRead[]>(`/restaurants/${restaurantId}/menu`, {}, accessToken),
}

export const slotsApi = {
  list: (accessToken: string, restaurantId?: number, status?: string) => {
    const params = new URLSearchParams()
    if (restaurantId) params.set('restaurant_id', String(restaurantId))
    if (status) params.set('status', status)
    const query = params.size ? `?${params.toString()}` : ''
    return apiRequest<SlotRead[]>(`/slots${query}`, {}, accessToken)
  },
  get: (accessToken: string, slotId: number) =>
    apiRequest<SlotRead>(`/slots/${slotId}`, {}, accessToken),
  create: (accessToken: string, request: SlotCreateRequest) =>
    apiRequest<SlotRead>(
      '/slots',
      { method: 'POST', body: JSON.stringify(request) },
      accessToken,
    ),
  join: (accessToken: string, slotId: number) =>
    apiRequest<SlotRead>(`/slots/${slotId}/join`, { method: 'POST' }, accessToken),
  leave: (accessToken: string, slotId: number) =>
    apiRequest<SlotRead>(
      `/slots/${slotId}/participants/me`,
      { method: 'DELETE' },
      accessToken,
    ),
}

export const ordersApi = {
  create: (accessToken: string, request: OrderCreateRequest) =>
    apiRequest<OrderRead>(
      '/orders',
      { method: 'POST', body: JSON.stringify(request) },
      accessToken,
    ),
  list: (
    accessToken: string,
    options: { limit?: number; offset?: number; status?: OrderStatus } = {},
  ) => {
    const params = new URLSearchParams()
    if (options.limit !== undefined) params.set('limit', String(options.limit))
    if (options.offset !== undefined) params.set('offset', String(options.offset))
    if (options.status) params.set('status', options.status)
    const query = params.size ? `?${params.toString()}` : ''
    return apiRequest<OrderRead[]>(`/orders/me${query}`, {}, accessToken)
  },
  get: (accessToken: string, orderId: number) =>
    apiRequest<OrderRead>(`/orders/${orderId}`, {}, accessToken),
  pickupCredential: (accessToken: string, orderId: number) =>
    apiRequest<PickupCredentialRead>(
      `/orders/${orderId}/pickup`,
      {},
      accessToken,
    ),
  payment: (accessToken: string, orderId: number, idempotencyKey: string) =>
    apiRequest<PaymentActionRead>(
      `/orders/${orderId}/payments`,
      { method: 'POST', headers: { 'Idempotency-Key': idempotencyKey } },
      accessToken,
    ),
  paymentHistory: (accessToken: string, orderId: number) =>
    apiRequest<PaymentAttemptRead[]>(`/orders/${orderId}/payments`, {}, accessToken),
  paymentSummary: (accessToken: string, orderId: number) =>
    apiRequest<OrderPaymentSummary>(
      `/orders/${orderId}/payments/summary`,
      {},
      accessToken,
    ),
  cancel: (accessToken: string, orderId: number, idempotencyKey: string) =>
    apiRequest<OrderCancellationRead>(
      `/orders/${orderId}/cancel`,
      { method: 'POST', headers: { 'Idempotency-Key': idempotencyKey } },
      accessToken,
    ),
}

export const rewardsApi = {
  me: (accessToken: string) =>
    apiRequest<StudentRewardsRead>('/rewards/me', {}, accessToken),
}

export const rewardQueryKeys = {
  all: ['student-rewards'] as const,
  me: (userId: number | null) => [...rewardQueryKeys.all, 'me', userId] as const,
}

export function clearRewardQueries(queryClient: QueryClient): void {
  queryClient.removeQueries({ queryKey: rewardQueryKeys.all })
}

export const restaurantQueryKeys = {
  all: ['restaurants'] as const,
  list: (userId: number | null | undefined) =>
    [...restaurantQueryKeys.all, 'list', userId] as const,
  detail: (userId: number | null, campusId: number | null, restaurantId: number) =>
    [...restaurantQueryKeys.all, 'detail', userId, campusId, restaurantId] as const,
  menu: (userId: number | null, campusId: number | null, restaurantId: number) =>
    [...restaurantQueryKeys.all, 'menu', userId, campusId, restaurantId] as const,
}

export function clearRestaurantQueries(queryClient: QueryClient): void {
  queryClient.removeQueries({ queryKey: restaurantQueryKeys.all })
}

export const slotQueryKeys = {
  all: ['slots'] as const,
  list: (userId: number | null, campusId: number | null) =>
    [...slotQueryKeys.all, 'list', userId, campusId] as const,
  detail: (userId: number | null, campusId: number | null, slotId: number) =>
    [...slotQueryKeys.all, 'detail', userId, campusId, slotId] as const,
}

export function clearSlotQueries(queryClient: QueryClient): void {
  queryClient.removeQueries({ queryKey: slotQueryKeys.all })
}

export const orderQueryKeys = {
  all: ['orders'] as const,
  list: (userId: number | null, status?: OrderStatus) =>
    [...orderQueryKeys.all, 'list', userId, status] as const,
  detail: (userId: number | null, orderId: number) =>
    [...orderQueryKeys.all, 'detail', userId, orderId] as const,
  payments: (userId: number | null, orderId: number) =>
    [...orderQueryKeys.all, 'payments', userId, orderId] as const,
  paymentSummary: (userId: number | null, orderId: number) =>
    [...orderQueryKeys.all, 'payment-summary', userId, orderId] as const,
  pickupCredential: (userId: number | null, orderId: number) =>
    [...orderQueryKeys.all, 'pickup-credential', userId, orderId] as const,
}

export function clearOrderQueries(queryClient: QueryClient): void {
  queryClient.removeQueries({ queryKey: orderQueryKeys.all })
}

export const healthQuery = () => apiRequest<HealthResponse>('/health')

export const operationsApi = {
  overview: (accessToken: string) =>
    apiRequest<OperationsOverview>('/operations/overview', {}, accessToken),
  batches: (accessToken: string, status?: BatchStatus) =>
    apiRequest<OperationsBatchRead[]>(
      `/operations/batches${status ? `?status=${encodeURIComponent(status)}` : ''}`,
      {},
      accessToken,
    ),
  batch: (accessToken: string, batchId: number) =>
    apiRequest<OperationsBatchRead>(
      `/operations/batches/${batchId}`,
      {},
      accessToken,
    ),
  assign: (
    accessToken: string,
    batchId: number,
    partnerName: string,
    partnerPhone: string,
  ) =>
    apiRequest<DeliveryAssignmentRead>(
      `/operations/batches/${batchId}/assignment`,
      {
        method: 'POST',
        body: JSON.stringify({
          partner_name: partnerName,
          partner_phone: partnerPhone,
        }),
      },
      accessToken,
    ),
  dispatch: (accessToken: string, batchId: number) =>
    apiRequest<DeliveryAssignmentRead>(
      `/operations/batches/${batchId}/dispatch`,
      { method: 'POST' },
      accessToken,
    ),
  markInTransit: (accessToken: string, batchId: number) =>
    apiRequest<DeliveryAssignmentRead>(
      `/operations/batches/${batchId}/assignment/status`,
      {
        method: 'PATCH',
        body: JSON.stringify({ status: 'IN_TRANSIT' }),
      },
      accessToken,
    ),
  arrive: (accessToken: string, batchId: number) =>
    apiRequest<DeliveryAssignmentRead>(
      `/operations/batches/${batchId}/arrival`,
      { method: 'POST' },
      accessToken,
    ),
  verifyPickup: (
    accessToken: string,
    orderId: number,
    credential: { otp_code?: string; qr_token?: string },
  ) =>
    apiRequest<unknown>(
      `/operations/orders/${orderId}/pickup/verify`,
      {
        method: 'POST',
        body: JSON.stringify(credential),
      },
      accessToken,
    ),
}

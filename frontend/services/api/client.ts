import type {
  HealthResponse,
  LoginRequest,
  TokenResponse,
  UserRead,
  WebSocketTicketResponse,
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

export const healthQuery = () => apiRequest<HealthResponse>('/health')

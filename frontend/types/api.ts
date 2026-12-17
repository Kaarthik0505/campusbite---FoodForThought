import type { components } from './generated-api'

export type Role = components['schemas']['Role']
export type LoginRequest = components['schemas']['LoginRequest']
export type MenuItemRead = components['schemas']['MenuItemRead']
export type RestaurantRead = components['schemas']['RestaurantRead']
export type SlotCreateRequest = components['schemas']['SlotCreateRequest']
export type SlotRead = components['schemas']['SlotRead']
export type TokenResponse = components['schemas']['TokenResponse']
export type UserRead = components['schemas']['UserRead']
export type WebSocketTicketResponse = components['schemas']['WebSocketTicketResponse']
export type HealthResponse = { status: string; database: string }

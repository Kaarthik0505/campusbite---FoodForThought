import type { components } from './generated-api'

export type Role = components['schemas']['Role']
export type LoginRequest = components['schemas']['LoginRequest']
export type MenuItemRead = components['schemas']['MenuItemRead']
export type OrderCreateRequest = components['schemas']['OrderCreateRequest']
export type OrderCancellationRead = components['schemas']['OrderCancellationRead']
export type OrderRead = components['schemas']['OrderRead']
export type OrderStatus = components['schemas']['OrderStatus']
export type PaymentActionRead = components['schemas']['PaymentActionRead']
export type PaymentAttemptRead = components['schemas']['PaymentAttemptRead']
export type RestaurantRead = components['schemas']['RestaurantRead']
export type SlotCreateRequest = components['schemas']['SlotCreateRequest']
export type SlotRead = components['schemas']['SlotRead']
export type TokenResponse = components['schemas']['TokenResponse']
export type UserRead = components['schemas']['UserRead']
export type WebSocketTicketResponse = components['schemas']['WebSocketTicketResponse']
export type HealthResponse = { status: string; database: string }

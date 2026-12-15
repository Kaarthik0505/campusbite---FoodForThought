import type { components } from './generated-api'

export type Role = components['schemas']['Role']
export type LoginRequest = components['schemas']['LoginRequest']
export type TokenResponse = components['schemas']['TokenResponse']
export type UserRead = components['schemas']['UserRead']
export type WebSocketTicketResponse = components['schemas']['WebSocketTicketResponse']
export type HealthResponse = { status: string; database: string }

export type BatchStatus = components['schemas']['BatchStatus']
export type OrderStatus = components['schemas']['OrderStatus']
export type PaymentStatus = components['schemas']['PaymentStatus']
export type RestaurantSummary = components['schemas']['RestaurantSummaryRead']
export type RestaurantOverview = components['schemas']['RestaurantOverviewRead']
export type BatchQueueItem = components['schemas']['BatchQueueItem']
export type BatchQueuePage = components['schemas']['BatchQueuePage']
export type BatchDetail = components['schemas']['BatchDetailRead']
export type BatchOrder = components['schemas']['BatchOrderRead']
export type BatchOrderItem = components['schemas']['BatchOrderItemRead']
export type PreparationItem = components['schemas']['PreparationItemRead']

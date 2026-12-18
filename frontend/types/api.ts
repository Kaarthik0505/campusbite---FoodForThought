import type { components } from './generated-api'

export type Role = components['schemas']['Role']
export type LoginRequest = components['schemas']['LoginRequest']
export type MenuItemRead = components['schemas']['MenuItemRead']
export type OrderCreateRequest = components['schemas']['OrderCreateRequest']
export type OrderRead = components['schemas']['OrderRead']
export type OrderStatus = components['schemas']['OrderStatus']
export type RestaurantRead = components['schemas']['RestaurantRead']
export type SlotCreateRequest = components['schemas']['SlotCreateRequest']
export type SlotRead = components['schemas']['SlotRead']
export type TokenResponse = components['schemas']['TokenResponse']
export type UserRead = components['schemas']['UserRead']
export type WebSocketTicketResponse = components['schemas']['WebSocketTicketResponse']
export type HealthResponse = { status: string; database: string }

export type BatchStatus =
  | 'CREATED'
  | 'SUBMITTED'
  | 'ACCEPTED'
  | 'PREPARING'
  | 'READY'
  | 'ASSIGNED'
  | 'DISPATCHED'
  | 'ARRIVED'
  | 'COMPLETED'
  | 'CANCELLED'

export type OperationsOverview = {
  total_batches: number
  ready_for_assignment: number
  active_deliveries: number
  arrived_batches: number
  completed_batches: number
}

export type DeliveryBatchRead = {
  id: number
  slot_id: number
  campus_id: number
  restaurant_id: number
  status: BatchStatus
  total_delivery_charge: string
  finalized_at: string | null
  created_at: string
  updated_at: string
}

export type DeliveryAssignmentRead = {
  id: number
  batch_id: number
  partner_name: string | null
  partner_phone: string | null
  status: 'UNASSIGNED' | 'ASSIGNED' | 'PICKED_UP' | 'IN_TRANSIT' | 'ARRIVED' | 'COMPLETED'
  assigned_at: string | null
  dispatched_at: string | null
  arrived_at: string | null
  created_at: string
  updated_at: string
}

export type OperationsBatchRead = DeliveryBatchRead & {
  assignment_status: DeliveryAssignmentRead['status'] | null
}

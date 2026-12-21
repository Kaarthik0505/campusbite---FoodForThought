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

<<<<<<< HEAD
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
=======
export type BatchStatus = components['schemas']['BatchStatus']
export type PaymentStatus = components['schemas']['PaymentStatus']
export type RestaurantSummary = components['schemas']['RestaurantSummaryRead']
export type RestaurantOverview = components['schemas']['RestaurantOverviewRead']
export type BatchQueueItem = components['schemas']['BatchQueueItem']
export type BatchQueuePage = components['schemas']['BatchQueuePage']
export type BatchDetail = components['schemas']['BatchDetailRead']
export type BatchOrder = components['schemas']['BatchOrderRead']
export type BatchOrderItem = components['schemas']['BatchOrderItemRead']
export type PreparationItem = components['schemas']['PreparationItemRead']

export type OperationsOverview = components['schemas']['OperationsOverviewRead']
export type OperationsBatch = components['schemas']['OperationsBatchRead']
export type OperationsBatchDetail = components['schemas']['OperationsBatchDetailRead']
export type DeliveryAssignmentRead = components['schemas']['DeliveryAssignmentRead']
export type PickupRecordRead = components['schemas']['PickupRecordRead']
>>>>>>> 3e886d1b61200c66f8e083713da35da0a749d665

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

export type Campus = {
  id: number
  created_at: string
  updated_at: string
  name: string
  code: string
  pickup_point_name: string
  is_active: boolean
}

export type Restaurant = {
  id: number
  created_at: string
  updated_at: string
  campus_id: number
  name: string
  cuisine_type: string
  base_delivery_fee: string
  is_active: boolean
}

export type MenuItem = {
  id: number
  created_at: string
  updated_at: string
  restaurant_id: number
  name: string
  description: string | null
  price: string
  is_available: boolean
}

export type Slot = {
  id: number
  created_at: string
  updated_at: string
  campus_id: number
  restaurant_id: number
  creator_id: number
  status: string
  duration_minutes: number
  starts_at: string
  expires_at: string
}

export type SlotParticipant = {
  id: number
  created_at: string
  updated_at: string
  slot_id: number
  user_id: number
  joined_at: string
  left_at: string | null
}

export type OrderItem = {
  id: number
  created_at: string
  updated_at: string
  menu_item_id: number
  name: string
  quantity: number
  unit_price: string
  line_total: string
}

export type OrderList = {
  id: number
  created_at: string
  updated_at: string
  slot_id: number
  restaurant_id: number
  campus_id: number
  status: OrderStatus
  payment_status: PaymentStatus
  items_subtotal: string
  delivery_share: string
  total_amount: string
}

export type OrderDetail = OrderList & {
  items: OrderItem[]
}

export type PaymentConfirmResponse = {
  id: number
  created_at: string
  updated_at: string
  slot_id: number
  restaurant_id: number
  campus_id: number
  status: OrderStatus
  payment_status: PaymentStatus
  items_subtotal: string
  delivery_share: string
  total_amount: string
}

export type PickupCredential = {
  order_id: number
  otp_code: string
  qr_token: string
}

export type OperationsOverview = {
  campus_count: number
  batch_count: number
  batch_status_counts: Record<string, number>
  assignment_count: number
  assignment_status_counts: Record<string, number>
  order_count: number
  order_status_counts: Record<string, number>
}

export type OperationsBatch = {
  id: number
  created_at: string
  updated_at: string
  slot_id: number
  campus_id: number
  restaurant_id: number
  status: string
  total_delivery_charge: string
  finalized_at: string | null
}

export type OperationsBatchDetail = OperationsBatch & {
  assignment_id: number | null
  assignment_status: string | null
  partner_name: string | null
  partner_phone: string | null
  pickup_point_name: string | null
}

export type DeliveryAssignmentRead = {
  id: number
  created_at: string
  updated_at: string
  batch_id: number
  partner_name: string | null
  partner_phone: string | null
  status: string
  assigned_at: string | null
  dispatched_at: string | null
  arrived_at: string | null
}

export type PickupRecordRead = {
  id: number
  created_at: string
  updated_at: string
  order_id: number
  is_collected: boolean
  collected_at: string | null
}

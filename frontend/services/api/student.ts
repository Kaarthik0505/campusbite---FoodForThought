import { apiRequest } from '@/services/api/client'
import type {
  Campus,
  MenuItem,
  OrderDetail,
  OrderList,
  OrderStatus,
  PaymentStatus,
  PickupCredential,
  Restaurant,
  Slot,
  SlotParticipant,
} from '@/types/api'

export type SlotFilters = {
  status?: string
  page?: number
  pageSize?: number
}

export type CreateSlotRequest = {
  restaurant_id: number
  duration_minutes?: number
  starts_at?: string
}

export type CreateOrderRequest = {
  slot_id: number
  items: { menu_item_id: number; quantity: number }[]
}

export type ConfirmPaymentResponse = {
  id: number
  status: OrderStatus
  payment_status: PaymentStatus
  items_subtotal: string
  delivery_share: string
  total_amount: string
}

export const studentQueryKeys = {
  campuses: ['student', 'campuses'] as const,
  restaurants: ['student', 'restaurants'] as const,
  restaurant: (restaurantId: number) => ['student', 'restaurant', restaurantId] as const,
  menu: (restaurantId: number) => ['student', 'menu', restaurantId] as const,
  slots: ['student', 'slots'] as const,
  slot: (slotId: number) => ['student', 'slot', slotId] as const,
  participants: (slotId: number) => ['student', 'participants', slotId] as const,
  myOrders: ['student', 'orders', 'me'] as const,
  order: (orderId: number) => ['student', 'order', orderId] as const,
  pickup: (orderId: number) => ['student', 'pickup', orderId] as const,
}

export const studentApi = {
  listCampuses: (accessToken?: string) =>
    apiRequest<Campus[]>('/student/campuses', {}, accessToken ?? undefined),

  listRestaurants: (accessToken: string) =>
    apiRequest<Restaurant[]>('/student/restaurants', {}, accessToken),

  getRestaurant: (accessToken: string, restaurantId: number) =>
    apiRequest<Restaurant>(
      `/student/restaurants/${restaurantId}`,
      {},
      accessToken,
    ),

  getMenu: (accessToken: string, restaurantId: number) =>
    apiRequest<MenuItem[]>(
      `/student/restaurants/${restaurantId}/menu`,
      {},
      accessToken,
    ),

  listSlots: (accessToken: string) =>
    apiRequest<Slot[]>('/student/slots', {}, accessToken),

  getSlot: (accessToken: string, slotId: number) =>
    apiRequest<Slot>(`/student/slots/${slotId}`, {}, accessToken),

  listSlotParticipants: (accessToken: string, slotId: number) =>
    apiRequest<SlotParticipant[]>(
      `/student/slots/${slotId}/participants`,
      {},
      accessToken,
    ),

  createSlot: (accessToken: string, body: CreateSlotRequest) =>
    apiRequest<Slot>(
      '/student/slots',
      { method: 'POST', body: JSON.stringify(body) },
      accessToken,
    ),

  joinSlot: (accessToken: string, slotId: number) =>
    apiRequest<SlotParticipant>(
      `/student/slots/${slotId}/participants`,
      { method: 'POST' },
      accessToken,
    ),

  leaveSlot: (accessToken: string, slotId: number) =>
    apiRequest<void>(
      `/student/slots/${slotId}/participants/me`,
      { method: 'DELETE' },
      accessToken,
    ),

  createOrder: (accessToken: string, body: CreateOrderRequest) =>
    apiRequest<OrderDetail>(
      '/student/orders',
      { method: 'POST', body: JSON.stringify(body) },
      accessToken,
    ),

  listMyOrders: (accessToken: string) =>
    apiRequest<OrderList[]>('/student/orders/me', {}, accessToken),

  getOrder: (accessToken: string, orderId: number) =>
    apiRequest<OrderDetail>(`/student/orders/${orderId}`, {}, accessToken),

  confirmPayment: (accessToken: string, orderId: number) =>
    apiRequest<ConfirmPaymentResponse>(
      `/student/orders/${orderId}/payment/confirm`,
      { method: 'POST' },
      accessToken,
    ),

  cancelOrder: (accessToken: string, orderId: number) =>
    apiRequest<OrderDetail>(
      `/student/orders/${orderId}/cancel`,
      { method: 'POST' },
      accessToken,
    ),

  getPickupCredential: (accessToken: string, orderId: number) =>
    apiRequest<PickupCredential>(
      `/student/orders/${orderId}/pickup`,
      {},
      accessToken,
    ),
}

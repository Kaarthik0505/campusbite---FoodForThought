import { z } from 'zod'

export const eventTypes = [
  'slot.created',
  'slot.updated',
  'slot.participant_joined',
  'slot.participant_left',
  'slot.reminder',
  'slot.locked',
  'slot.expired',
  'batch.created',
  'batch.updated',
  'restaurant.batch_accepted',
  'restaurant.preparation_updated',
  'batch.ready',
  'delivery.assigned',
  'delivery.dispatched',
  'delivery.arrived',
  'pickup.available',
  'pickup.completed',
  'order.item_rejected',
  'fleet.allocated',
  'fleet.progress',
] as const

export const eventEnvelopeSchema = z.object({
  event_id: z.uuid(),
  event_type: z.enum(eventTypes),
  occurred_at: z.iso.datetime(),
  entity_id: z.string(),
  payload: z.record(z.string(), z.unknown()),
})

export type CampusBiteEvent = z.infer<typeof eventEnvelopeSchema>
export type CampusBiteEventType = (typeof eventTypes)[number]

export const studentOrderTrackingEventTypes: ReadonlySet<CampusBiteEventType> = new Set([
  'slot.created',
  'slot.updated',
  'slot.participant_joined',
  'slot.participant_left',
  'slot.locked',
  'slot.expired',
  'batch.created',
  'batch.updated',
  'restaurant.batch_accepted',
  'restaurant.preparation_updated',
  'batch.ready',
  'delivery.assigned',
  'delivery.dispatched',
  'delivery.arrived',
  'pickup.available',
  'pickup.completed',
  'order.item_rejected',
  'fleet.allocated',
  'fleet.progress',
])

export type SubscriptionScope = 'role' | 'campus' | 'restaurant' | 'slot' | 'batch' | 'order'
export type SubscriptionMessage =
  | { action: 'subscribe' | 'unsubscribe'; scope: 'role' }
  | {
      action: 'subscribe' | 'unsubscribe'
      scope: Exclude<SubscriptionScope, 'role'>
      entity_id: number
    }

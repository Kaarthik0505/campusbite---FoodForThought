'use client'

import { useEffect } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useCampusBiteWebSocket } from '@/services/websocket/client'
import { useAuthStore } from '@/store/useAuthStore'
import type { CampusBiteEvent } from '@/types/websocket'

const INVALIDATING_EVENTS = new Set([
  'batch.created',
  'batch.updated',
  'restaurant.batch_accepted',
  'restaurant.preparation_updated',
  'batch.ready',
  'order.item_rejected',
  'fleet.allocated',
  'fleet.progress',
])

export function useRestaurantEvents(batchId?: number, orderIds: number[] = []) {
  const queryClient = useQueryClient()
  const restaurantId = useAuthStore((state) => state.user?.restaurant_id)

  const { subscribe, status } = useCampusBiteWebSocket((event: CampusBiteEvent) => {
    if (!INVALIDATING_EVENTS.has(event.event_type)) return
    void queryClient.invalidateQueries({ queryKey: ['restaurant'] })
  })

  useEffect(() => {
    if (restaurantId != null) {
      subscribe({ action: 'subscribe', scope: 'restaurant', entity_id: restaurantId })
    }
  }, [subscribe, restaurantId])

  useEffect(() => {
    if (batchId !== undefined) {
      subscribe({ action: 'subscribe', scope: 'batch', entity_id: batchId })
    }
  }, [subscribe, batchId])

  const orderIdsKey = orderIds.join(',')
  useEffect(() => {
    if (!orderIdsKey) return
    for (const token of orderIdsKey.split(',')) {
      subscribe({ action: 'subscribe', scope: 'order', entity_id: Number(token) })
    }
  }, [subscribe, orderIdsKey])

  return status
}

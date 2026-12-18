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
])

export function useRestaurantEvents(batchId?: number) {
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

  return status
}

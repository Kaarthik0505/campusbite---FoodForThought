'use client'

import { useCallback, useEffect, useRef } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { operationsApi } from '@/services/api/operations'
import { useCampusBiteWebSocket } from '@/services/websocket/client'
import { useAuthStore } from '@/store/useAuthStore'
import type { CampusBiteEvent } from '@/types/websocket'

const OPERATIONS_EVENTS = new Set([
  'batch.created',
  'batch.updated',
  'batch.ready',
  'delivery.assigned',
  'delivery.dispatched',
  'delivery.arrived',
  'pickup.completed',
  'fleet.allocated',
  'fleet.progress',
])

export function OperationsEventsBridge() {
  const queryClient = useQueryClient()
  const accessToken = useAuthStore((state) => state.accessToken)
  const previousStatus = useRef<string | null>(null)
  const refreshRoomsRef = useRef<() => Promise<void>>(async () => {})
  const { subscribe, status } = useCampusBiteWebSocket((event: CampusBiteEvent) => {
    if (OPERATIONS_EVENTS.has(event.event_type)) {
      void queryClient.invalidateQueries({ queryKey: ['operations'] })
      if (event.event_type === 'batch.created') {
        void refreshRoomsRef.current().catch((error: unknown) => {
          console.error('Unable to subscribe to newly created batch event rooms.', error)
        })
      }
    }
  })

  const refreshBatchRooms = useCallback(async () => {
    if (!accessToken) return
    for (let page = 1; ; page += 1) {
      const batches = await operationsApi.listBatches(accessToken, {
        page,
        pageSize: 100,
      })
      for (const batch of batches) {
        subscribe({ action: 'subscribe', scope: 'batch', entity_id: batch.id })
        subscribe({ action: 'subscribe', scope: 'campus', entity_id: batch.campus_id })
        subscribe({
          action: 'subscribe',
          scope: 'restaurant',
          entity_id: batch.restaurant_id,
        })
      }
      if (batches.length < 100) return
    }
  }, [accessToken, subscribe])

  useEffect(() => {
    refreshRoomsRef.current = refreshBatchRooms
  }, [refreshBatchRooms])

  useEffect(() => {
    subscribe({ action: 'subscribe', scope: 'role' })
  }, [subscribe])

  useEffect(() => {
    if (status === 'connected' && previousStatus.current !== 'connected') {
      void queryClient.invalidateQueries({ queryKey: ['operations'] })
      void refreshBatchRooms().catch((error: unknown) => {
        console.error('Unable to subscribe to operations batch event rooms.', error)
      })
    }
    previousStatus.current = status
  }, [accessToken, queryClient, refreshBatchRooms, status, subscribe])

  return null
}

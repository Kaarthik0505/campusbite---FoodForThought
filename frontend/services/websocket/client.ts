'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { authApi } from '@/services/api/client'
import { useAuthStore } from '@/store/useAuthStore'
import {
  eventEnvelopeSchema,
  type CampusBiteEvent,
  type SubscriptionMessage,
} from '@/types/websocket'

export type SocketStatus = 'disconnected' | 'connecting' | 'connected' | 'error'

function websocketUrl(): string {
  return process.env.NEXT_PUBLIC_WS_URL ?? 'ws://localhost:8000/api/v1/ws'
}

export function useCampusBiteWebSocket(
  onEvent: (event: CampusBiteEvent) => void,
): {
  status: SocketStatus
  subscribe: (subscription: SubscriptionMessage) => void
} {
  const accessToken = useAuthStore((state) => state.accessToken)
  const [status, setStatus] = useState<SocketStatus>('disconnected')
  const socketRef = useRef<WebSocket | null>(null)
  const callbackRef = useRef(onEvent)
  const subscriptionsRef = useRef<SubscriptionMessage[]>([])

  useEffect(() => {
    callbackRef.current = onEvent
  }, [onEvent])

  useEffect(() => {
    if (!accessToken) {
      return
    }

    let cancelled = false
    let retryTimer: ReturnType<typeof setTimeout> | undefined
    let attempt = 0
    let socket: WebSocket | null = null

    const connect = async (): Promise<void> => {
      setStatus('connecting')
      try {
        const { ticket } = await authApi.websocketTicket(accessToken)
        if (cancelled) return
        socket = new WebSocket(`${websocketUrl()}?ticket=${encodeURIComponent(ticket)}`)
        socketRef.current = socket

        socket.onopen = () => {
          attempt = 0
          setStatus('connected')
          for (const subscription of subscriptionsRef.current) {
            socket?.send(JSON.stringify(subscription))
          }
        }
        socket.onmessage = (message) => {
          try {
            const parsed: unknown = JSON.parse(String(message.data))
            const event = eventEnvelopeSchema.safeParse(parsed)
            if (event.success) callbackRef.current(event.data)
          } catch {
            setStatus('error')
          }
        }
        socket.onerror = () => setStatus('error')
        socket.onclose = () => {
          if (cancelled) return
          setStatus('connecting')
          const delay = Math.min(500 * 2 ** attempt, 30_000)
          attempt += 1
          retryTimer = setTimeout(() => void connect(), delay)
        }
      } catch {
        if (cancelled) return
        setStatus('connecting')
        const delay = Math.min(500 * 2 ** attempt, 30_000)
        attempt += 1
        retryTimer = setTimeout(() => void connect(), delay)
      }
    }

    void connect()
    return () => {
      cancelled = true
      if (retryTimer) clearTimeout(retryTimer)
      socket?.close()
      socketRef.current = null
    }
  }, [accessToken])

  const subscribe = useCallback((subscription: SubscriptionMessage) => {
    const serialized = JSON.stringify(subscription)
    if (
      !subscriptionsRef.current.some(
        (existing) => JSON.stringify(existing) === serialized,
      )
    ) {
      subscriptionsRef.current = [...subscriptionsRef.current, subscription]
    }
    if (socketRef.current?.readyState === WebSocket.OPEN) {
      socketRef.current.send(serialized)
    }
  }, [])

  return { status: accessToken ? status : 'disconnected', subscribe }
}

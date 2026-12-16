'use client'

import { useParams } from 'next/navigation'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useAuthStore } from '@/store/useAuthStore'
import { useRouter } from 'next/navigation'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { ApiError } from '@/services/api/client'
import {
  studentApi,
  studentQueryKeys,
} from '@/services/api/student'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'
import type { Role, Slot, SlotParticipant } from '@/types/api'

export default function SlotDetailPage() {
  const params = useParams<{ slotId: string }>()
  const slotId = Number(params.slotId)
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const queryClient = useQueryClient()
  const router = useRouter()

  const slotQuery = useQuery({
    queryKey: studentQueryKeys.slot(slotId),
    queryFn: () => studentApi.getSlot(accessToken as string, slotId),
    enabled: Boolean(accessToken),
  })

  const participantsQuery = useQuery({
    queryKey: studentQueryKeys.participants(slotId),
    queryFn: () =>
      studentApi.listSlotParticipants(accessToken as string, slotId),
    enabled: Boolean(accessToken) && !!slotQuery.data,
  })

  const joinMutation = useMutation({
    mutationFn: () =>
      studentApi.joinSlot(accessToken as string, slotId),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: studentQueryKeys.participants(slotId),
      })
      void queryClient.invalidateQueries({ queryKey: studentQueryKeys.slot(slotId) })
    },
  })

  const leaveMutation = useMutation({
    mutationFn: () =>
      studentApi.leaveSlot(accessToken as string, slotId),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: studentQueryKeys.participants(slotId),
      })
      void queryClient.invalidateQueries({ queryKey: studentQueryKeys.slot(slotId) })
      router.replace('/student/slots')
    },
  })

  const error = slotQuery.error ?? participantsQuery.error
  const errorMessage =
    error instanceof ApiError && typeof error.detail === 'string'
      ? error.detail
      : error
        ? 'Unable to load slot.'
        : null

  if (errorMessage) return <ErrorState message={errorMessage} />
  if (slotQuery.isLoading || participantsQuery.isLoading)
    return <LoadingState label="Loading slot…" />
  if (!slotQuery.data || !participantsQuery.data) return null

  const slot: Slot = slotQuery.data
  const participants: SlotParticipant[] = participantsQuery.data
  const isParticipant = participants.some(
    (p) => p.user_id === user?.id && p.left_at === null
  )

  return (
    <WorkspaceShell role={user?.role as Role}>
      <div className="space-y-6">
        <div>
          <p className="text-sm font-medium text-primary">Student workspace</p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight">
            Slot {slot.id}
          </h1>
          <p className="mt-2 text-sm leading-6 text-muted">
            Status: {slot.status} &bull; {slot.duration_minutes} minutes
          </p>
          <p className="text-sm leading-6 text-muted">
            Starts:{' '}
            {new Date(slot.starts_at).toLocaleString()} &bull; Expires:{' '}
            {new Date(slot.expires_at).toLocaleString()}
          </p>
        </div>

        <section>
          <h2 className="text-lg font-semibold">Participants</h2>
          {participants.length === 0 ? (
            <EmptyState
              title="No participants yet"
              description="Be the first to join this slot."
            />
          ) : (
            <ul className="space-y-2">
              {participants.map((p: SlotParticipant) => (
                <li key={p.id} className="text-sm">
                  User {p.user_id} joined at {new Date(p.joined_at).toLocaleString()}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section>
          {isParticipant ? (
            <button
              className="inline-flex items-center gap-2 rounded-lg border border-border bg-destructive text-white px-4 py-2 text-sm hover:bg-red-700"
              disabled={leaveMutation.isPending}
              onClick={() => void leaveMutation.mutate()}
            >
              {leaveMutation.isPending ? 'Leaving…' : 'Leave slot'}
            </button>
          ) : (
            <button
              className="inline-flex items-center gap-2 rounded-lg border border-border bg-primary text-primary-foreground px-4 py-2 text-sm hover:bg-primary/90"
              disabled={joinMutation.isPending}
              onClick={() => void joinMutation.mutate()}
            >
              {joinMutation.isPending ? 'Joining…' : 'Join slot'}
            </button>
          )}
        </section>
      </div>
    </WorkspaceShell>
  )
}

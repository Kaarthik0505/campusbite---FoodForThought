'use client'

import { useQuery } from '@tanstack/react-query'
import { useAuthStore } from '@/store/useAuthStore'
import { LoadingState } from '@/components/common/LoadingState'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { ApiError } from '@/services/api/client'
import { studentApi, studentQueryKeys } from '@/services/api/student'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'
import type { Role } from '@/types/api'

export default function StudentHomePage() {
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)

  const campusesQuery = useQuery({
    queryKey: studentQueryKeys.campuses,
    queryFn: () => studentApi.listCampuses(accessToken as string),
    enabled: Boolean(accessToken),
  })

  const error = campusesQuery.error
  const errorMessage =
    error instanceof ApiError && typeof error.detail === 'string'
      ? error.detail
      : error
        ? 'Unable to load campuses.'
        : null

  if (errorMessage) return <ErrorState message={errorMessage} />
  if (campusesQuery.isLoading || !campusesQuery.data)
    return <LoadingState label="Loading campuses…" />

  return (
    <WorkspaceShell role={user?.role as Role}>
      <div className="space-y-6">
        <div>
          <p className="text-sm font-medium text-primary">Student workspace</p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight">Campus discovery</h1>
          {user?.campus_id && campusesQuery.data.some((c) => c.id === user.campus_id) && (
            <p className="mt-2 text-sm leading-6 text-muted">
              Discover restaurants and slots on your campus:{" "}
              {campusesQuery.data.find((c) => c.id === user.campus_id)?.name}
            </p>
          )}
        </div>

        <section>
          <h2 className="text-lg font-semibold">Active campuses</h2>
          {campusesQuery.data.length === 0 ? (
            <EmptyState
              title="No active campuses"
              description="There are no active campuses available at the moment."
            />
          ) : (
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {campusesQuery.data.map((campus) => (
                <li
                  key={campus.id}
                  className="rounded-xl border border-border bg-card p-4"
                >
                  <h3 className="font-semibold">{campus.name}</h3>
                  <p className="text-xs text-muted">{campus.code}</p>
                  <p className="text-xs text-muted">{campus.pickup_point_name}</p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </WorkspaceShell>
  )
}

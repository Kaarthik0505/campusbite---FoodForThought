'use client'

import { useState } from 'react'
import { useParams } from 'next/navigation'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useAuthStore } from '@/store/useAuthStore'
import { useRouter } from 'next/navigation'
import { ErrorState } from '@/components/common/ErrorState'
import { ApiError } from '@/services/api/client'
import { operationsApi } from '@/services/api/operations'
import { WorkspaceShell } from '@/components/common/WorkspaceShell'
import type { Role } from '@/types/api'

export default function OperationsPickupVerifyPage() {
  const params = useParams<{ orderId: string }>()
  const orderId = params.orderId ? Number(params.orderId) : null
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const queryClient = useQueryClient()
  const router = useRouter()

  const [credential, setCredential] = useState<'otp' | 'qr'>('otp')
  const [inputValue, setInputValue] = useState('')

  const verifyMutation = useMutation({
    mutationFn: () =>
      operationsApi.verifyPickup(accessToken as string, orderId!, {
        otp_code: credential === 'otp' ? inputValue : undefined,
        qr_token: credential === 'qr' ? inputValue : undefined,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ['operations', 'batches', 'ALL', 1],
      })
      setInputValue('')
      router.replace('/operations/deliveries')
    },
  })

  const error = verifyMutation.error
  const errorMessage =
    error instanceof ApiError && typeof error.detail === 'string'
      ? error.detail
      : error
        ? 'Verification failed.'
        : null

  if (!orderId) {
    return (
      <WorkspaceShell role={user?.role as Role}>
        <div className="space-y-6">
          <div>
            <p className="text-sm font-medium text-primary">Operations workspace</p>
            <h1 className="mt-1 text-3xl font-bold tracking-tight">Pickup verification</h1>
          </div>
          <ErrorState message="No order specified." />
        </div>
      </WorkspaceShell>
    )
  }

  return (
    <WorkspaceShell role={user?.role as Role}>
      <div className="space-y-6">
        <div>
          <p className="text-sm font-medium text-primary">Operations workspace</p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight">
            Verify pickup — Order {orderId}
          </h1>
          <p className="mt-2 text-sm leading-6 text-muted">
            Enter the student&apos;s pickup credential to collect their order.
          </p>
        </div>

        {errorMessage ? <ErrorState message={errorMessage} /> : null}

        <section>
          <h2 className="text-lg font-semibold">Verify credential</h2>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              void verifyMutation.mutate()
            }}
            className="flex flex-col sm:flex-row gap-3 max-w-md"
          >
            <div className="flex items-center gap-2 rounded-lg border border-border px-3 py-2">
              <label className="flex items-center gap-2 cursor-pointer select-none text-sm">
                <input
                  type="radio"
                  name="credential"
                  value="otp"
                  checked={credential === 'otp'}
                  onChange={() => setCredential('otp')}
                  className="form-radio"
                />
                OTP
              </label>
              <label className="flex items-center gap-2 cursor-pointer select-none text-sm">
                <input
                  type="radio"
                  name="credential"
                  value="qr"
                  checked={credential === 'qr'}
                  onChange={() => setCredential('qr')}
                  className="form-radio"
                />
                QR
              </label>
            </div>
            <input
              type="text"
              placeholder="Enter credential"
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              disabled={verifyMutation.isPending}
              className="flex-1 rounded-lg border border-border px-3 py-2 text-sm"
            />
            <button
              type="submit"
              disabled={verifyMutation.isPending || !inputValue}
              className="rounded-lg border border-border bg-primary text-primary-foreground px-4 py-2 text-sm hover:bg-primary/90 disabled:opacity-50"
            >
              {verifyMutation.isPending ? 'Verifying…' : 'Verify pickup'}
            </button>
          </form>
        </section>
      </div>
    </WorkspaceShell>
  )
}

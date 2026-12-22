'use client'

import { Suspense, useEffect } from 'react'
import { useParams, useRouter, useSearchParams } from 'next/navigation'
import { LoadingState } from '@/components/common/LoadingState'

function LegacyOrderRedirect() {
  const params = useParams<{ slotId: string }>()
  const router = useRouter()
  const searchParams = useSearchParams()
  const outletId = searchParams.get('outletId')

  useEffect(() => {
    const outletQuery = outletId ? `&outletId=${encodeURIComponent(outletId)}` : ''
    router.replace(
      `/student/cart?slotId=${encodeURIComponent(params.slotId)}${outletQuery}`,
    )
  }, [outletId, params.slotId, router])

  return <LoadingState label="Opening your CampusBite cart..." />
}

export default function LegacySlotOrderPage() {
  return (
    <Suspense fallback={<LoadingState label="Opening your CampusBite cart..." />}>
      <LegacyOrderRedirect />
    </Suspense>
  )
}

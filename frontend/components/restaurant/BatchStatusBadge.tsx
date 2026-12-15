import type { BatchStatus } from '@/types/api'

const styles: Record<BatchStatus, string> = {
  CREATED: 'bg-amber-50 text-amber-800 border-amber-200',
  SUBMITTED: 'bg-amber-50 text-amber-800 border-amber-200',
  ACCEPTED: 'bg-blue-50 text-blue-800 border-blue-200',
  PREPARING: 'bg-violet-50 text-violet-800 border-violet-200',
  READY: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  ASSIGNED: 'bg-cyan-50 text-cyan-800 border-cyan-200',
  DISPATCHED: 'bg-cyan-50 text-cyan-800 border-cyan-200',
  ARRIVED: 'bg-teal-50 text-teal-800 border-teal-200',
  COMPLETED: 'bg-slate-100 text-slate-700 border-slate-200',
  CANCELLED: 'bg-red-50 text-red-700 border-red-200',
}

export function BatchStatusBadge({ status }: { status: BatchStatus }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${styles[status]}`}
    >
      {status}
    </span>
  )
}

import { EmptyState } from '@/components/common/EmptyState'
import { BatchCard } from '@/components/restaurant/BatchCard'
import type { BatchQueueItem } from '@/types/api'

export function BatchQueue({ batches }: { batches: BatchQueueItem[] }) {
  if (batches.length === 0) {
    return (
      <EmptyState
        title="No batches in this view"
        description="When students finalize an order batch for your restaurant it will appear here."
      />
    )
  }

  return (
    <ul className="space-y-3">
      {batches.map((batch) => (
        <li key={batch.id}>
          <BatchCard batch={batch} />
        </li>
      ))}
    </ul>
  )
}

import { EmptyState } from '@/components/common/EmptyState'

export default function RestaurantDashboardPage() {
  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm font-medium text-primary">Member 2 workspace</p>
        <h1 className="mt-1 text-3xl font-bold tracking-tight">Restaurant dashboard</h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
          Shared application foundation is ready. Batch review and preparation workflows are
          intentionally left to the restaurant feature branch.
        </p>
      </div>
      <EmptyState
        title="Restaurant features are not part of this baseline"
        description="This route is a role-protected workspace shell. No batch queue or preparation controls are implemented here."
      />
    </div>
  )
}

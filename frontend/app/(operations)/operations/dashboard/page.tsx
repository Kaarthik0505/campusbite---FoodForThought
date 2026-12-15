import { EmptyState } from '@/components/common/EmptyState'

export default function OperationsDashboardPage() {
  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm font-medium text-primary">Member 3 workspace</p>
        <h1 className="mt-1 text-3xl font-bold tracking-tight">Operations dashboard</h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
          Shared application foundation is ready. Dispatch, delivery assignment, and pickup
          verification workflows are intentionally left to the operations feature branch.
        </p>
      </div>
      <EmptyState
        title="Operations features are not part of this baseline"
        description="This route is a role-protected workspace shell. No dispatch or pickup workflow is implemented here."
      />
    </div>
  )
}

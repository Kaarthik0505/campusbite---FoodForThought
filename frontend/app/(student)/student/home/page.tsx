import { EmptyState } from '@/components/common/EmptyState'

export default function StudentHomePage() {
  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm font-medium text-primary">Member 1 workspace</p>
        <h1 className="mt-1 text-3xl font-bold tracking-tight">Student home</h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
          Shared application foundation is ready. Campus discovery, menus, slots, and orders are
          intentionally left to the student feature branch.
        </p>
      </div>
      <EmptyState
        title="Student features are not part of this baseline"
        description="This route is a role-protected workspace shell. No ordering, checkout, or business workflow is implemented here."
      />
    </div>
  )
}

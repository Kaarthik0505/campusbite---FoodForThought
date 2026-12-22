import type { SlotRead } from '@/types/api'

export type SlotStatusFilter = 'ALL' | 'OPEN' | 'CLOSED' | 'EXPIRED' | 'CANCELLED'

type CampusSlotStatusFilterProps = Readonly<{
  cancelledAvailable: boolean
  value: SlotStatusFilter
  onChange: (value: SlotStatusFilter) => void
}>

const baseOptions: ReadonlyArray<{ label: string; value: SlotStatusFilter }> = [
  { label: 'All', value: 'ALL' },
  { label: 'Open', value: 'OPEN' },
  { label: 'Closed', value: 'CLOSED' },
  { label: 'Expired', value: 'EXPIRED' },
]

export function filterSlotsByStatus(
  slots: readonly SlotRead[],
  filter: SlotStatusFilter,
): SlotRead[] {
  if (filter === 'ALL') return [...slots]
  if (filter === 'OPEN') return slots.filter((slot) => slot.status === 'OPEN')
  if (filter === 'CLOSED') return slots.filter((slot) => slot.status !== 'OPEN')
  return slots.filter((slot) => slot.status === filter)
}

export function CampusSlotStatusFilter({
  cancelledAvailable,
  value,
  onChange,
}: CampusSlotStatusFilterProps) {
  const options = cancelledAvailable
    ? [...baseOptions, { label: 'Cancelled', value: 'CANCELLED' as const }]
    : baseOptions

  return (
    <div
      aria-label="Filter slots by status"
      className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 scrollbar-none"
      role="group"
    >
      {options.map(({ label, value: optionValue }) => (
        <button
          aria-pressed={value === optionValue}
          className={`min-h-10 shrink-0 whitespace-nowrap rounded-full px-4 text-xs font-semibold transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF5200] ${
            value === optionValue
              ? 'bg-[#FF5200] text-white shadow-[0_4px_12px_rgba(255,82,0,0.2)]'
              : 'bg-[#F1EFF0] text-[#27243A] hover:bg-[#E8E5E6]'
          }`}
          key={optionValue}
          onClick={() => onChange(optionValue)}
          type="button"
        >
          {label}
        </button>
      ))}
    </div>
  )
}

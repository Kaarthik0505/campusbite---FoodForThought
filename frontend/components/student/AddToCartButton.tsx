type AddToCartButtonProps = Readonly<{
  itemName: string
  quantity: number
  isAvailable: boolean
  canAdd: boolean
  disabledDescriptionId?: string
  onAdd: () => void
  onIncrement: () => void
  onDecrement: () => void
}>

export function AddToCartButton({
  itemName,
  quantity,
  isAvailable,
  canAdd,
  disabledDescriptionId,
  onAdd,
  onIncrement,
  onDecrement,
}: AddToCartButtonProps) {
  if (!isAvailable) {
    return (
      <button
        className="min-w-[88px] rounded-lg border border-swiggy-border bg-swiggy-canvas px-3 py-2 text-xs font-bold text-swiggy-muted"
        disabled
        type="button"
      >
        Unavailable
      </button>
    )
  }

  if (quantity === 0) {
    return (
      <button
        aria-label={`Add ${itemName}`}
        aria-describedby={!canAdd ? disabledDescriptionId : undefined}
        className="min-w-[88px] rounded-lg border border-swiggy-green bg-white px-4 py-2 text-sm font-extrabold text-swiggy-green transition hover:bg-swiggy-green hover:text-white active:bg-swiggy-green-dark focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange disabled:cursor-not-allowed disabled:opacity-55"
        disabled={!canAdd}
        onClick={onAdd}
        type="button"
      >
        ADD
      </button>
    )
  }

  return (
    <div
      aria-label={`${itemName} quantity`}
      className="inline-flex items-center gap-3 rounded-full border border-swiggy-orange bg-swiggy-orange-soft px-2 py-1 text-swiggy-orange"
      role="group"
    >
      <button
        aria-label={`Remove one ${itemName}`}
        className="grid size-7 place-items-center rounded-full text-lg font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
        onClick={onDecrement}
        type="button"
      >
        −
      </button>
      <span aria-live="polite" className="min-w-4 text-center text-sm font-extrabold">
        {quantity}
      </span>
      <button
        aria-label={`Add one ${itemName}`}
        className="grid size-7 place-items-center rounded-full text-lg font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange disabled:cursor-not-allowed disabled:opacity-40"
        disabled={!canAdd}
        onClick={onIncrement}
        type="button"
      >
        +
      </button>
    </div>
  )
}

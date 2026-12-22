'use client'

import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import type { MenuItemRead } from '@/types/api'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
})

type SpecialInstructionsSheetProps = Readonly<{
  item: MenuItemRead
  initialQuantity: number
  initialInstructions: string
  onClose: () => void
  onAdd: (quantity: number, specialInstructions: string) => void
}>

export function SpecialInstructionsSheet({
  item,
  initialQuantity,
  initialInstructions,
  onClose,
  onAdd,
}: SpecialInstructionsSheetProps) {
  const [quantity, setQuantity] = useState(Math.max(1, initialQuantity))
  const [specialInstructions, setSpecialInstructions] = useState(initialInstructions)
  const closeButtonRef = useRef<HTMLButtonElement>(null)
  const dialogRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const previouslyFocused =
      document.activeElement instanceof HTMLElement ? document.activeElement : null
    closeButtonRef.current?.focus()

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onClose()
        return
      }
      if (event.key === 'Tab') {
        const focusableElements = Array.from(
          dialogRef.current?.querySelectorAll<HTMLElement>(
            'button:not([disabled]), textarea:not([disabled])',
          ) ?? [],
        )
        if (focusableElements.length === 0) return
        const firstElement = focusableElements[0]
        const lastElement = focusableElements[focusableElements.length - 1]
        if (event.shiftKey && document.activeElement === firstElement) {
          event.preventDefault()
          lastElement.focus()
        } else if (!event.shiftKey && document.activeElement === lastElement) {
          event.preventDefault()
          firstElement.focus()
        }
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      previouslyFocused?.focus()
    }
  }, [onClose])

  const total = Number(item.price) * quantity

  return (
    <div className="fixed inset-0 z-[60] flex items-end justify-center">
      <button
        aria-label="Close item details"
        className="absolute inset-0 bg-swiggy-ink/50 focus-visible:outline-2 focus-visible:outline-white"
        onClick={onClose}
        type="button"
      />
      <div
        aria-labelledby="special-instructions-title"
        aria-modal="true"
        className="relative z-10 w-full max-w-[430px]"
        ref={dialogRef}
        role="dialog"
      >
        <button
          aria-label="Close item details"
          className="absolute -top-12 right-5 grid size-10 place-items-center rounded-full bg-white text-swiggy-ink shadow-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
          onClick={onClose}
          ref={closeButtonRef}
          type="button"
        >
          <X aria-hidden="true" className="size-5" />
        </button>
        <section
          className="max-h-[85dvh] overflow-y-auto rounded-t-[24px] bg-white px-5 pb-[max(20px,env(safe-area-inset-bottom))] pt-6 shadow-2xl"
        >
          <h2
            className="text-xl font-extrabold text-swiggy-ink"
            id="special-instructions-title"
          >
            {item.name}
          </h2>
          <p className="mt-1 text-sm text-swiggy-muted">
            {currency.format(Number(item.price))} each
          </p>

          <div className="mt-5 flex items-center justify-between">
            <span className="text-sm font-semibold text-swiggy-ink">Quantity</span>
            <div className="inline-flex items-center gap-3 rounded-full border border-swiggy-orange bg-swiggy-orange-soft px-2 py-1 text-swiggy-orange">
              <button
                aria-label={`Decrease ${item.name} quantity`}
                className="grid size-8 place-items-center rounded-full text-lg font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
                disabled={quantity <= 1}
                onClick={() => setQuantity((current) => Math.max(1, current - 1))}
                type="button"
              >
                −
              </button>
              <span aria-live="polite" className="min-w-4 text-center text-sm font-extrabold">
                {quantity}
              </span>
              <button
                aria-label={`Increase ${item.name} quantity`}
                className="grid size-8 place-items-center rounded-full text-lg font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
                onClick={() => setQuantity((current) => current + 1)}
                type="button"
              >
                +
              </button>
            </div>
          </div>

          <label className="mt-5 block">
            <span className="text-sm font-semibold text-swiggy-ink">
              Special instructions <span className="font-normal text-swiggy-muted">· optional</span>
            </span>
            <textarea
              className="mt-2 min-h-24 w-full resize-y rounded-xl border border-swiggy-border bg-white p-3 text-sm text-swiggy-ink outline-none placeholder:text-swiggy-muted focus:border-swiggy-orange focus:ring-2 focus:ring-swiggy-orange/15"
              onChange={(event) => setSpecialInstructions(event.target.value)}
              placeholder="Any preferences for this item?"
              value={specialInstructions}
            />
          </label>

          <div className="sticky bottom-0 -mx-5 mt-5 border-t border-swiggy-border bg-white px-5 pb-2 pt-4">
            <button
              className="w-full rounded-xl bg-swiggy-orange px-4 py-3.5 text-sm font-extrabold text-white transition hover:bg-[#e64a00] active:bg-[#cc4200] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-swiggy-orange"
              onClick={() => onAdd(quantity, specialInstructions)}
              type="button"
            >
              Add Item | {currency.format(total)}
            </button>
          </div>
        </section>
      </div>
    </div>
  )
}

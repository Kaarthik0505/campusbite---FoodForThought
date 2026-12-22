'use client'

import Image from 'next/image'
import { useState } from 'react'
import { Search, Star, Utensils } from 'lucide-react'
import { getMenuItemImageUrl } from '@/components/student/foodImageCatalog'
import type { MenuItemRead } from '@/types/api'

export type CampusMenuFilter = 'ALL' | 'VEG' | 'NON_VEG' | 'BESTSELLERS'

type MenuItemWithAttributes = MenuItemRead & {
  imageUrl?: string | null
  image_url?: string | null
  photoUrl?: string | null
  photo_url?: string | null
  isVegetarian?: boolean
  is_vegetarian?: boolean
  isBestseller?: boolean
  is_bestseller?: boolean
  is_best_seller?: boolean
}

type CampusOutletMenuProps = Readonly<{
  items: readonly MenuItemRead[]
  search: string
  onSearchChange: (value: string) => void
  vegetarianOnly: boolean
  filter: CampusMenuFilter
  onFilterChange: (filter: CampusMenuFilter) => void
  quantities: Record<string, number>
  canAddItems: boolean
  disabledDescriptionId: string
  onAdd: (item: MenuItemRead) => void
  onIncrement: (item: MenuItemRead) => void
  onDecrement: (item: MenuItemRead) => void
}>

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
})

const filterOptions: ReadonlyArray<{
  label: string
  value: CampusMenuFilter
  marker: 'all' | 'veg' | 'non-veg' | 'bestseller'
}> = [
  { label: 'All', value: 'ALL', marker: 'all' },
  { label: 'Veg only', value: 'VEG', marker: 'veg' },
  { label: 'Non-Veg', value: 'NON_VEG', marker: 'non-veg' },
  { label: 'Bestsellers', value: 'BESTSELLERS', marker: 'bestseller' },
]

function getMenuMetadata(item: MenuItemRead): MenuItemWithAttributes {
  return item as MenuItemWithAttributes
}

function getVegetarianFlag(item: MenuItemRead): boolean | undefined {
  const metadata = getMenuMetadata(item)
  if (typeof metadata.is_vegetarian === 'boolean') return metadata.is_vegetarian
  if (typeof metadata.isVegetarian === 'boolean') return metadata.isVegetarian
  return undefined
}

function getBestsellerFlag(item: MenuItemRead): boolean {
  const metadata = getMenuMetadata(item)
  return (
    metadata.is_bestseller === true ||
    metadata.is_best_seller === true ||
    metadata.isBestseller === true
  )
}

export function filterCampusMenuItems(
  items: readonly MenuItemRead[],
  search: string,
  filter: CampusMenuFilter,
  vegetarianOnly: boolean,
): MenuItemRead[] {
  const query = search.trim().toLocaleLowerCase()
  return items.filter((item) => {
    const metadata = getVegetarianFlag(item)
    const isVegetarian = metadata === true
    const matchesDietFilter =
      filter === 'ALL' ||
      (filter === 'VEG' && isVegetarian) ||
      (filter === 'NON_VEG' && metadata === false) ||
      (filter === 'BESTSELLERS' && getBestsellerFlag(item))
    const matchesSearch =
      query.length === 0 ||
      `${item.name} ${item.description ?? ''}`.toLocaleLowerCase().includes(query)
    return (
      matchesDietFilter &&
      matchesSearch &&
      (!vegetarianOnly || isVegetarian)
    )
  })
}

function getMenuItemImage(item: MenuItemRead): string {
  return getMenuItemImageUrl(getMenuMetadata(item))
}

const fallbackMenuImage = '/food-images/menu/idli-sambar.png'

function MenuItemPhoto({
  imageUrl,
  itemName,
}: Readonly<{ imageUrl: string; itemName: string }>) {
  const [failed, setFailed] = useState(false)

  return (
    <Image
      alt={`${itemName} dish photo`}
      className="object-cover"
      data-testid="menu-item-photo"
      fill
      onError={() => setFailed(true)}
      quality={90}
      sizes="76px"
      src={failed ? fallbackMenuImage : imageUrl}
    />
  )
}

function MenuItemRow({
  item,
  quantity,
  canAddItems,
  disabledDescriptionId,
  onAdd,
  onIncrement,
  onDecrement,
}: Readonly<{
  item: MenuItemRead
  quantity: number
  canAddItems: boolean
  disabledDescriptionId: string
  onAdd: () => void
  onIncrement: () => void
  onDecrement: () => void
}>) {
  const imageUrl = getMenuItemImage(item)
  const vegetarian = getVegetarianFlag(item)
  const price = Number(item.price)

  return (
    <article className="flex min-w-0 items-center gap-3 rounded-[16px] border border-[#F2D1C4] bg-white/95 p-3 shadow-[0_3px_10px_rgba(80,48,38,0.04)]">
      <div className="min-w-0 flex-1">
        <div className="flex min-w-0 items-center gap-1.5">
          {typeof vegetarian === 'boolean' ? (
            <span
              aria-label={vegetarian ? 'Vegetarian' : 'Non-Vegetarian'}
              className={`grid size-3.5 shrink-0 place-items-center rounded-[3px] border ${
                vegetarian ? 'border-[#16A34A]' : 'border-[#DC2626]'
              }`}
              role="img"
            >
              <span
                className={`size-1.5 rounded-full ${
                  vegetarian ? 'bg-[#16A34A]' : 'bg-[#DC2626]'
                }`}
              />
            </span>
          ) : null}
          <h3 className="min-w-0 truncate text-sm font-bold text-[#17120F]">{item.name}</h3>
          {getBestsellerFlag(item) ? (
            <Star
              aria-label="Bestseller"
              className="size-3.5 shrink-0 fill-[#D97706] text-[#D97706]"
            />
          ) : null}
        </div>
        <p className="mt-1 line-clamp-2 text-[11px] leading-4 text-[#635B56]">
          {item.description || 'No description provided.'}
        </p>
        <p className="mt-1.5 text-sm font-extrabold text-[#17120F]">
          {Number.isFinite(price) ? currency.format(price) : 'Price unavailable'}
        </p>
      </div>

      <div className="relative aspect-square size-[76px] shrink-0 overflow-hidden rounded-xl border border-[#F1D4C8] bg-[#FFF7F2]">
        <MenuItemPhoto imageUrl={imageUrl} itemName={item.name} />
      </div>

      {!item.is_available ? (
        <span className="shrink-0 rounded-full bg-[#F3F0ED] px-2.5 py-1.5 text-[10px] font-bold text-[#6B625D]">
          Unavailable
        </span>
      ) : quantity > 0 ? (
        <div
          aria-label={`${item.name} quantity`}
          className="inline-flex shrink-0 items-center gap-1 rounded-full border border-[#16A34A] bg-[#F0FDF4] px-1.5 py-1 text-[#15803D]"
          role="group"
        >
          <button
            aria-label={`Remove one ${item.name}`}
            className="grid size-6 place-items-center text-base font-bold"
            onClick={onDecrement}
            type="button"
          >
            −
          </button>
          <span aria-live="polite" className="min-w-4 text-center text-xs font-bold">
            {quantity}
          </span>
          <button
            aria-label={`Add one ${item.name}`}
            className="grid size-6 place-items-center text-base font-bold"
            disabled={!canAddItems}
            onClick={onIncrement}
            type="button"
          >
            +
          </button>
        </div>
      ) : (
        <button
          aria-describedby={!canAddItems ? disabledDescriptionId : undefined}
          aria-label={`Add ${item.name}`}
          className="shrink-0 whitespace-nowrap rounded-full border border-[#16A34A] bg-[#F0FDF4] px-2.5 py-1.5 text-[11px] font-bold text-[#15803D] disabled:cursor-not-allowed disabled:opacity-55"
          disabled={!canAddItems}
          onClick={onAdd}
          type="button"
        >
          ADD +
        </button>
      )}
    </article>
  )
}

export function CampusOutletMenu({
  items,
  search,
  onSearchChange,
  vegetarianOnly,
  filter,
  onFilterChange,
  quantities,
  canAddItems,
  disabledDescriptionId,
  onAdd,
  onIncrement,
  onDecrement,
}: CampusOutletMenuProps) {
  const visibleItems = filterCampusMenuItems(items, search, filter, vegetarianOnly)

  return (
    <section aria-labelledby="outlet-menu-heading" className="space-y-3">
      <div>
        <h2 className="text-lg font-extrabold text-[#110500]" id="outlet-menu-heading">
          Choose menu items
        </h2>
        <p className="mt-0.5 text-xs text-[#635B56]">
          Select from available dishes to add to your group slot
        </p>
      </div>

      <label className="flex h-10 min-w-0 items-center gap-2 rounded-full border border-[#F2D1C4] bg-white px-3 text-[#71655F]">
        <Search aria-hidden="true" className="size-4 shrink-0" />
        <span className="sr-only">Search for dishes</span>
        <input
          className="min-w-0 flex-1 bg-transparent text-xs text-[#17120F] outline-none placeholder:text-[#71655F]"
          onChange={(event) => onSearchChange(event.target.value)}
          placeholder="Search for dishes..."
          type="search"
          value={search}
        />
      </label>

      <div
        aria-label="Menu item filters"
        className="-mx-1 flex min-w-0 gap-2 overflow-x-auto overscroll-x-contain px-1 pb-2 scroll-px-3 scrollbar-none"
        role="group"
      >
        {filterOptions.map(({ label, value, marker }) => (
          <button
            aria-pressed={filter === value}
            className={`inline-flex min-h-9 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 text-[11px] font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF5200] ${
              filter === value
                ? 'border-[#FF5200] bg-[#FF5200] text-white'
                : 'border-[#F2D1C4] bg-[#FFF9F5] text-[#2A2420]'
            }`}
            key={value}
            onClick={() => onFilterChange(value)}
            type="button"
          >
            {marker === 'veg' ? (
              <span aria-hidden="true" className="size-2.5 rounded-full bg-[#16A34A]" />
            ) : marker === 'non-veg' ? (
              <span aria-hidden="true" className="size-2.5 rounded-full bg-[#DC2626]" />
            ) : marker === 'bestseller' ? (
              <Star aria-hidden="true" className="size-3.5 fill-[#D97706] text-[#D97706]" />
            ) : marker === 'all' ? (
              <Utensils aria-hidden="true" className="size-3.5" />
            ) : null}
            {label}
          </button>
        ))}
      </div>

      {visibleItems.length ? (
        <div className="space-y-2.5">
          {visibleItems.map((item) => (
            <MenuItemRow
              canAddItems={canAddItems}
              disabledDescriptionId={disabledDescriptionId}
              item={item}
              key={item.id}
              onAdd={() => onAdd(item)}
              onDecrement={() => onDecrement(item)}
              onIncrement={() => onIncrement(item)}
              quantity={quantities[String(item.id)] ?? 0}
            />
          ))}
        </div>
      ) : items.length ? (
        <p className="rounded-xl border border-dashed border-[#E8DAD5] bg-white p-4 text-sm text-[#6B5149]">
          No menu items match these filters.
        </p>
      ) : null}
    </section>
  )
}

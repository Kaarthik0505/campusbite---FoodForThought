export type SelectedOrderItem = {
  itemId: number
  quantity: number
}

export type OrderItemCreatePayload = {
  menu_item_id: number
  quantity: number
  special_instructions?: string
}

export function buildOrderItemsPayload(
  selectedItems: SelectedOrderItem[],
  specialInstructions: Record<string, string>,
): OrderItemCreatePayload[] {
  return selectedItems.map(({ itemId, quantity }) => {
    const trimmed = specialInstructions[String(itemId)]?.trim()
    return trimmed
      ? { menu_item_id: itemId, quantity, special_instructions: trimmed }
      : { menu_item_id: itemId, quantity }
  })
}

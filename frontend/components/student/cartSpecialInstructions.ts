export type CartScope = Readonly<{
  userId: number
  slotId: number
  restaurantId: number
}>

function getPrefix(scope: CartScope): string {
  return `campusbite-cart-instructions:${scope.userId}:${scope.slotId}:${scope.restaurantId}:`
}

function getItemKey(scope: CartScope, menuItemId: number): string {
  return `${getPrefix(scope)}${menuItemId}`
}

export function getCartSpecialInstructions(
  scope: CartScope,
  menuItemId: number,
): string {
  if (typeof window === 'undefined') return ''
  return window.sessionStorage.getItem(getItemKey(scope, menuItemId)) ?? ''
}

export function setCartSpecialInstructions(
  scope: CartScope,
  menuItemId: number,
  instructions: string,
): void {
  if (typeof window === 'undefined') return
  const key = getItemKey(scope, menuItemId)
  const normalized = instructions.trim()
  if (normalized) {
    window.sessionStorage.setItem(key, normalized)
  } else {
    window.sessionStorage.removeItem(key)
  }
}

export function clearCartSpecialInstructions(scope: CartScope): void {
  if (typeof window === 'undefined') return
  const prefix = getPrefix(scope)
  for (let index = window.sessionStorage.length - 1; index >= 0; index -= 1) {
    const key = window.sessionStorage.key(index)
    if (key?.startsWith(prefix)) window.sessionStorage.removeItem(key)
  }
}

export function clearUserCartSpecialInstructions(userId: number): void {
  if (typeof window === 'undefined') return
  const prefix = `campusbite-cart-instructions:${userId}:`
  for (let index = window.sessionStorage.length - 1; index >= 0; index -= 1) {
    const key = window.sessionStorage.key(index)
    if (key?.startsWith(prefix)) window.sessionStorage.removeItem(key)
  }
}

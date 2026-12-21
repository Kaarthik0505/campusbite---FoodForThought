import test from 'node:test'
import assert from 'node:assert/strict'
import { buildOrderItemsPayload } from '../lib/orderPayload.ts'

test('maps special_instructions to the matching menu_item_id', () => {
  const payload = buildOrderItemsPayload(
    [
      { itemId: 10, quantity: 2 },
      { itemId: 20, quantity: 1 },
    ],
    {
      '10': '  Extra spicy, no onions  ',
      '20': '',
    },
  )

  assert.deepEqual(payload, [
    { menu_item_id: 10, quantity: 2, special_instructions: 'Extra spicy, no onions' },
    { menu_item_id: 20, quantity: 1 },
  ])
})

test('omits special_instructions when whitespace-only or missing', () => {
  const payload = buildOrderItemsPayload([{ itemId: 5, quantity: 3 }], { '5': '   ' })
  assert.deepEqual(payload, [{ menu_item_id: 5, quantity: 3 }])
})

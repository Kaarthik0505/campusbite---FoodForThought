import { expect, test, type Page } from '@playwright/test'

const apiPrefix = '/api/v1'

function slotResponse(isJoined: boolean) {
  const now = Date.now()
  return {
    id: 37,
    created_at: new Date(now - 60_000).toISOString(),
    updated_at: new Date(now - 60_000).toISOString(),
    campus_id: 4,
    restaurant_id: 12,
    creator_id: 8,
    status: 'OPEN',
    duration_minutes: 45,
    starts_at: new Date(now - 60_000).toISOString(),
    expires_at: new Date(now + 44 * 60_000).toISOString(),
    restaurant_name: 'Test Campus Canteen',
    cuisine_type: 'South Indian',
    participant_count: 2,
    is_joined: isJoined,
  }
}

async function mockCampusApi(page: Page, initiallyJoined: boolean) {
  let joined = initiallyJoined
  let menuRequests = 0
  let createdOrder: Record<string, unknown> | null = null
  let paymentAttempt: Record<string, unknown> | null = null
  let lastOrderRequest: Record<string, unknown> | null = null

  await page.addInitScript(() => {
    localStorage.setItem(
      'campusbite-auth',
      JSON.stringify({
        state: {
          accessToken: 'e2e-token',
          user: {
            id: 8,
            created_at: '2026-01-01T12:00:00Z',
            updated_at: '2026-01-01T12:00:00Z',
            email: 'student@example.test',
            full_name: 'Test Student',
            role: 'STUDENT',
            campus_id: 4,
            restaurant_id: null,
          },
        },
        version: 0,
      }),
    )
  })

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const { pathname } = new URL(request.url())
    const endpoint = pathname.slice(pathname.indexOf(apiPrefix) + apiPrefix.length)

    if (endpoint === '/restaurants' && request.method() === 'GET') {
      await route.fulfill({
        json: [
          {
            id: 12,
            campus_id: 4,
            name: 'Test Campus Canteen',
            cuisine_type: 'South Indian',
            base_delivery_fee: '0',
            is_active: true,
            campus_name: 'Test Campus',
            pickup_point_name: 'Main Canteen',
            description: '',
            available_menu_item_count: 1,
          },
        ],
      })
      return
    }

    if (endpoint === '/slots' && request.method() === 'GET') {
      await route.fulfill({ json: [slotResponse(joined)] })
      return
    }

    if (endpoint === '/slots/37' && request.method() === 'GET') {
      await route.fulfill({ json: slotResponse(joined) })
      return
    }

    if (endpoint === '/slots/37/join' && request.method() === 'POST') {
      joined = true
      await route.fulfill({ json: slotResponse(true) })
      return
    }

    if (endpoint === '/restaurants/12/menu' && request.method() === 'GET') {
      menuRequests += 1
      await route.fulfill({
        json: [
          {
            id: 91,
            restaurant_id: 12,
            name: 'Test Menu Item',
            description: 'A live menu fixture for the route check.',
            price: '90.00',
            is_available: true,
          },
        ],
      })
      return
    }

    if (endpoint === '/orders' && request.method() === 'POST') {
      lastOrderRequest = request.postDataJSON() as Record<string, unknown>
      const requestItems = (lastOrderRequest.items ?? []) as Array<{
        menu_item_id: number
        quantity: number
        special_instructions?: string | null
      }>
      const subtotal = requestItems.reduce((sum, item) => sum + item.quantity * 90, 0)
      const createdAt = new Date().toISOString()
      createdOrder = {
        id: 555,
        created_at: createdAt,
        updated_at: createdAt,
        batch_id: null,
        slot_id: 37,
        user_id: 8,
        restaurant_id: 12,
        campus_id: 4,
        status: 'PENDING_PAYMENT',
        payment_status: 'PENDING',
        batch_status: null,
        delivery_status: null,
        pickup_point_name: 'Main Canteen',
        items_subtotal: subtotal.toFixed(2),
        direct_item_tax_total: '0.00',
        shared_item_charge_amount: '0.00',
        delivery_fee: '0.00',
        platform_fee: '0.00',
        total_amount: subtotal.toFixed(2),
        items: requestItems.map((item, index) => ({
          id: index + 1,
          created_at: createdAt,
          updated_at: createdAt,
          order_id: 555,
          menu_item_id: item.menu_item_id,
          menu_item_name: 'Test Menu Item',
          quantity: item.quantity,
          special_instructions: item.special_instructions ?? null,
          unit_price: '90.00',
          line_total: (item.quantity * 90).toFixed(2),
          direct_tax_amount: '0.00',
          rejected_at: null,
          rejection_reason: null,
          refund_status: null,
        })),
      }
      await route.fulfill({ json: createdOrder })
      return
    }

    if (endpoint === '/orders/me' && request.method() === 'GET') {
      await route.fulfill({ json: createdOrder ? [createdOrder] : [] })
      return
    }

    if (endpoint === '/orders/555' && request.method() === 'GET') {
      await route.fulfill({
        json: createdOrder ?? { detail: 'Create a test order before fetching it.' },
      })
      return
    }

    if (endpoint === '/orders/555/payments/summary' && request.method() === 'GET') {
      const total = String((createdOrder as Record<string, unknown> | null)?.total_amount ?? '0.00')
      await route.fulfill({
        json: {
          order_id: 555,
          original_payment_amount: paymentAttempt ? total : null,
          successful_refund_total: '0.00',
          net_paid_amount: paymentAttempt ? total : '0.00',
        },
      })
      return
    }

    if (endpoint === '/orders/555/payments' && request.method() === 'GET') {
      await route.fulfill({ json: paymentAttempt ? [paymentAttempt] : [] })
      return
    }

    if (endpoint === '/orders/555/payments' && request.method() === 'POST') {
      const order = createdOrder as Record<string, unknown> | null
      const total = String(order?.total_amount ?? '0.00')
      if (order) {
        createdOrder = {
          ...order,
          status: 'CONFIRMED',
          payment_status: 'PAID',
          updated_at: new Date().toISOString(),
        }
      }
      paymentAttempt = {
        id: 'payment-e2e',
        order_id: 555,
        original_payment_attempt_id: null,
        attempt_type: 'PAYMENT',
        amount: total,
        refund_kind: null,
        status: 'SUCCEEDED',
        completed_at: new Date().toISOString(),
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      }
      await route.fulfill({
        json: {
          attempt: paymentAttempt,
          order: createdOrder,
        },
      })
      return
    }

    if (endpoint === '/auth/ws-ticket' && request.method() === 'POST') {
      await route.fulfill({ json: { ticket: 'e2e-ticket', expires_in: 30 } })
      return
    }

    await route.fulfill({
      status: 404,
      json: { detail: `Unhandled test API request: ${endpoint}` },
    })
  })

  return {
    getMenuRequestCount: () => menuRequests,
    getLastOrderRequest: () => lastOrderRequest,
  }
}

async function expectOutletsTabActive(page: Page) {
  await expect(
    page.getByRole('link', { name: 'Outlets', exact: true }),
  ).toHaveAttribute('aria-current', 'page')
  await expectNoHorizontalOverflow(page)
}

async function expectNoHorizontalOverflow(page: Page) {
  const widths = await page.evaluate(() => ({
    document: document.documentElement.scrollWidth,
    viewport: window.innerWidth,
  }))
  expect(widths.document).toBeLessThanOrEqual(widths.viewport)
}

function trackLocalFoodImageFailures(page: Page): string[] {
  const failures: string[] = []
  const isFoodImageUrl = (url: string) => {
    try {
      const requestUrl = new URL(url)
      const optimizedPath = requestUrl.searchParams.get('url') ?? ''
      return decodeURIComponent(`${requestUrl.pathname}${optimizedPath}`).includes('/food-images/')
    } catch {
      return url.includes('/food-images/')
    }
  }
  page.on('requestfailed', (request) => {
    if (isFoodImageUrl(request.url())) failures.push(request.url())
  })
  page.on('response', (response) => {
    if (isFoodImageUrl(response.url()) && !response.ok()) {
      failures.push(`${response.status()} ${response.url()}`)
    }
  })
  return failures
}

async function expectImagesReady(page: Page) {
  const images = page.locator('img')
  await images.evaluateAll((elements) => {
    elements.forEach((element) => {
      const image = element as HTMLImageElement
      image.loading = 'eager'
    })
  })
  await expect
    .poll(() =>
      images.evaluateAll((elements) =>
        elements.every((element) => {
          const image = element as HTMLImageElement
          return image.complete && image.naturalWidth > 0
        }),
      ),
    )
    .toBe(true)
}

test('Order Now from Slots opens the selected outlet and menu', async ({ page }) => {
  await mockCampusApi(page, true)
  await page.goto('/student/slots')

  await page.getByRole('link', { name: 'Order Now' }).click()

  await expect(page).toHaveURL(/\/student\/outlets\?slotId=37&outletId=12/)
  await expect(page.getByRole('heading', { name: 'Test Campus Canteen' })).toBeVisible()
  await expect(page.getByText('Pickup preference', { exact: true })).toBeVisible()
  await expect(page.getByText('Test Menu Item')).toBeVisible()
  await expectOutletsTabActive(page)
})

test('joining a slot from Food home opens that slot in Outlets', async ({ page }) => {
  await mockCampusApi(page, false)
  await page.goto('/student/home')

  await page.getByRole('button', { name: 'Join Slot' }).click()

  await expect(page).toHaveURL(/\/student\/outlets\?slotId=37&outletId=12/)
  await expect(page.getByRole('heading', { name: 'Test Campus Canteen' })).toBeVisible()
  await expect(page.getByText('Pickup preference', { exact: true })).toBeVisible()
  await expect(page.getByText('Test Menu Item')).toBeVisible()
  await expectOutletsTabActive(page)
})

test('direct Outlets without a joined slot shows CTAs and directory only', async ({
  page,
}) => {
  const api = await mockCampusApi(page, false)
  await page.goto('/student/outlets')

  await expect(
    page.getByRole('heading', { name: 'Start with a campus slot' }),
  ).toBeVisible()
  await expect(page.getByRole('link', { name: 'Create a slot' })).toHaveAttribute(
    'href',
    '/student/slots',
  )
  await expect(
    page.getByRole('link', { name: 'Join an open slot' }),
  ).toHaveAttribute('href', '/student/slots')
  await expect(page.getByRole('heading', { name: 'Campus outlets' })).toBeVisible()
  await expect(page.getByText('Pickup preference')).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'Choose menu items' })).toHaveCount(0)
  await expect(page.getByText('Test Menu Item')).toHaveCount(0)
  expect(api.getMenuRequestCount()).toBe(0)
  await expectOutletsTabActive(page)
})

test('category photos load locally without broken requests', async ({ page }) => {
  const failedFoodImageRequests = trackLocalFoodImageFailures(page)
  await mockCampusApi(page, false)
  await page.goto('/student/home')

  const images = page.getByTestId('food-category-image')
  await expect(images).toHaveCount(9)
  await expectImagesReady(page)
  await expectNoHorizontalOverflow(page)
  expect(failedFoodImageRequests).toEqual([])
})

test('category artwork falls back if its local source cannot load', async ({ page }) => {
  await page.route('**/_next/image**', (route) => {
    const imagePath = new URL(route.request().url()).searchParams.get('url')
    if (imagePath === '/food-images/menu/masala-dosa.png') {
      return route.fulfill({ status: 404, body: 'missing test image' })
    }
    return route.continue()
  })
  await mockCampusApi(page, false)
  await page.goto('/student/home')

  const image = page.locator(
    'button[data-category-id="dosa"] [data-testid="food-category-image"]',
  )
  await image.scrollIntoViewIfNeeded()
  await expect
    .poll(() => image.evaluate((element) => (element as HTMLImageElement).naturalWidth))
    .toBeGreaterThan(0)
})

test('outlet dish photos load locally with no clipped menu controls', async ({ page }) => {
  const failedFoodImageRequests = trackLocalFoodImageFailures(page)
  await mockCampusApi(page, true)
  await page.goto('/student/outlets?slotId=37&outletId=12')

  const menuImages = page.getByTestId('menu-item-photo')
  await expect(menuImages).toHaveCount(1)
  await menuImages.scrollIntoViewIfNeeded()
  await expectImagesReady(page)
  await expect(page.getByRole('button', { name: 'Add Test Menu Item' })).toBeVisible()
  expect(failedFoodImageRequests).toEqual([])
  await expectNoHorizontalOverflow(page)
})

test('legacy slot-order links redirect into the CampusBite cart', async ({ page }) => {
  await mockCampusApi(page, true)
  await page.goto('/student/slots/37/order?outletId=12')

  await expect(page).toHaveURL(/\/student\/cart\?slotId=37&outletId=12/)
  await expect(page.getByRole('heading', { name: 'Your cart', exact: true })).toBeVisible()
  await expectOutletsTabActive(page)
})

test('Outlets cart stays in CampusBite through payment and refreshed order history', async ({
  page,
}) => {
  const api = await mockCampusApi(page, true)
  await page.goto('/student/outlets?slotId=37&outletId=12')

  await page.getByRole('button', { name: 'Add Test Menu Item' }).click()
  await page.getByRole('link', { name: /View cart/ }).click()
  await expect(page).toHaveURL(/\/student\/cart\?slotId=37&outletId=12/)
  await expect(page.getByRole('heading', { name: 'Your cart', exact: true })).toBeVisible()
  await expectOutletsTabActive(page)
  await page.getByRole('button', { name: 'Increase Test Menu Item quantity' }).click()
  await page.getByLabel(/Special instructions/).fill('Pack separately')
  await expect(page.getByText('₹180.00').first()).toBeVisible()
  await page.getByRole('link', { name: /Back to Test Campus Canteen/ }).click()
  await expect(page).toHaveURL(/\/student\/outlets\?slotId=37&outletId=12/)
  await page.getByRole('link', { name: /View cart/ }).click()
  await expect(page.getByLabel(/Special instructions/)).toHaveValue('Pack separately')

  await page.getByRole('button', { name: 'Continue to payment' }).click()
  await expect(page).toHaveURL(/\/student\/orders\/555/)
  await expect(page.getByText('CampusBite simulated payment')).toBeVisible()
  await expect(
    page.getByRole('link', { name: 'My Orders', exact: true }),
  ).toHaveAttribute('aria-current', 'page')
  expect(api.getLastOrderRequest()).toMatchObject({
    slot_id: 37,
    items: [
      {
        menu_item_id: 91,
        quantity: 2,
        special_instructions: 'Pack separately',
      },
    ],
  })
  await page.getByRole('button', { name: 'Pay Now' }).click()
  await expect(page.getByText('Payment succeeded. The server confirmed your order.')).toBeVisible()
  await page.getByRole('link', { name: 'My Orders', exact: true }).click()
  await expect(page).toHaveURL(/\/student\/orders$/)
  await expect(page.getByText('Payment: PAID')).toBeVisible()
  await expect(page.getByText('Slot #37')).toBeVisible()
  await expect(
    page.getByRole('link', { name: 'My Orders', exact: true }),
  ).toHaveAttribute('aria-current', 'page')
  await expectNoHorizontalOverflow(page)
})

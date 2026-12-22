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

    if (endpoint === '/orders' && request.method() === 'GET') {
      await route.fulfill({ json: [] })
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

  return () => menuRequests
}

async function expectOutletsTabActive(page: Page) {
  await expect(
    page.getByRole('link', { name: 'Outlets', exact: true }),
  ).toHaveAttribute('aria-current', 'page')
  const widths = await page.evaluate(() => ({
    document: document.documentElement.scrollWidth,
    viewport: window.innerWidth,
  }))
  expect(widths.document).toBeLessThanOrEqual(widths.viewport)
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
  const getMenuRequestCount = await mockCampusApi(page, false)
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
  expect(getMenuRequestCount()).toBe(0)
  await expectOutletsTabActive(page)
})

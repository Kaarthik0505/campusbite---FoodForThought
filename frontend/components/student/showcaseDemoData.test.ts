import { describe, expect, it } from 'vitest'
import {
  filterShowcaseRestaurants,
  SHOWCASE_RESTAURANTS,
  type ShowcaseFilters,
  type ShowcaseRestaurant,
} from './showcaseDemoData'

const noFilters: ShowcaseFilters = {
  search: '',
  cuisine: 'All',
  vegetarianOnly: false,
  openSlotsOnly: false,
  lowFeeFirst: false,
  ratingsOnly: false,
  deliveryFilter: null,
}

describe('isolated food discovery showcase data', () => {
  it('contains the requested demo feed size with unique IDs', () => {
    expect(SHOWCASE_RESTAURANTS).toHaveLength(900)
    expect(new Set(SHOWCASE_RESTAURANTS.map((restaurant) => restaurant.id)).size).toBe(900)
  })

  it('composes search, cuisine, dietary, slot, and delivery filters', () => {
    const sample = {
      ...SHOWCASE_RESTAURANTS[1],
      name: 'North Gate Masala',
      cuisine: 'Indian',
      neighborhood: 'North Gate',
      isVegetarian: true,
      hasOpenSlot: true,
      isFastDelivery: true,
    }
    const filtered = filterShowcaseRestaurants([sample], {
      ...noFilters,
      search: 'north gate',
      cuisine: 'Indian',
      vegetarianOnly: true,
      openSlotsOnly: true,
      deliveryFilter: 'fast-delivery',
    })

    expect(filtered.length).toBeGreaterThan(0)
    expect(
      filtered.every(
        (restaurant) =>
          restaurant.neighborhood === 'North Gate' &&
          restaurant.cuisine === 'Indian' &&
          restaurant.isVegetarian &&
          restaurant.hasOpenSlot &&
          restaurant.isFastDelivery,
      ),
    ).toBe(true)
  })

  it('sorts a new result by delivery fee without mutating demo data', () => {
    const source: ShowcaseRestaurant[] = [
      { ...SHOWCASE_RESTAURANTS[1], deliveryFee: 80 },
      { ...SHOWCASE_RESTAURANTS[2], deliveryFee: 25 },
    ]
    const result = filterShowcaseRestaurants(source, {
      ...noFilters,
      lowFeeFirst: true,
    })

    expect(result.map((restaurant) => restaurant.deliveryFee)).toEqual([25, 80])
    expect(source.map((restaurant) => restaurant.deliveryFee)).toEqual([80, 25])
  })

  it('keeps the ratings filter limited to illustrative 4.0+ demo records', () => {
    const result = filterShowcaseRestaurants(SHOWCASE_RESTAURANTS, {
      ...noFilters,
      ratingsOnly: true,
    })

    expect(result.length).toBeGreaterThan(0)
    expect(result.every((restaurant) => restaurant.rating >= 4)).toBe(true)
  })

  it('matches food category labels against isolated demo listing categories', () => {
    const result = filterShowcaseRestaurants(SHOWCASE_RESTAURANTS, {
      ...noFilters,
      cuisine: 'Noodles',
    })

    expect(result.length).toBeGreaterThan(0)
    expect(result.every((restaurant) => restaurant.category === 'Noodles')).toBe(true)
  })
})

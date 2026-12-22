export type ShowcaseRestaurant = Readonly<{
  id: number
  name: string
  cuisine: string
  category: string
  neighborhood: string
  prepMinutes: number
  rating: number
  reviewCount: number
  minimumOrder: number
  deliveryFee: number
  isVegetarian: boolean
  isFastDelivery: boolean
  hasOpenSlot: boolean
}>

export type ShowcaseDeliveryFilter = 'minimum-order' | 'fast-delivery' | null

export type ShowcaseFilters = Readonly<{
  search: string
  cuisine: string
  vegetarianOnly: boolean
  openSlotsOnly: boolean
  lowFeeFirst: boolean
  ratingsOnly: boolean
  deliveryFilter: ShowcaseDeliveryFilter
}>

const templates = [
  { name: 'Copper Bowl', cuisine: 'Indian', category: 'Rice bowls' },
  { name: 'Little Noodle House', cuisine: 'Asian', category: 'Noodles' },
  { name: 'Olive & Oven', cuisine: 'Italian', category: 'Pizza' },
  { name: 'Green Spoon', cuisine: 'Healthy', category: 'Fresh bowls' },
  { name: 'Tandoor Lane', cuisine: 'Indian', category: 'North Indian' },
  { name: 'Crisp Corner', cuisine: 'Fast food', category: 'Burgers' },
  { name: 'Saffron Table', cuisine: 'Indian', category: 'Thalis' },
  { name: 'Bento Garden', cuisine: 'Asian', category: 'Rice bowls' },
  { name: 'Pasta Picnic', cuisine: 'Italian', category: 'Pasta' },
  { name: 'The Dosa Room', cuisine: 'South Indian', category: 'Dosa' },
  { name: 'Steam Basket', cuisine: 'Asian', category: 'Dumplings' },
  { name: 'Daily Crumb', cuisine: 'Cafe', category: 'Bakery' },
  { name: 'Pepper & Lime', cuisine: 'Mexican', category: 'Wraps' },
  { name: 'Bean There Cafe', cuisine: 'Cafe', category: 'Coffee' },
  { name: 'Harvest Plate', cuisine: 'Healthy', category: 'Salads' },
  { name: 'Firewood Kitchen', cuisine: 'Italian', category: 'Wood-fired pizza' },
  { name: 'Curry Leaf Club', cuisine: 'South Indian', category: 'Meals' },
  { name: 'The Wok Stop', cuisine: 'Asian', category: 'Stir fry' },
]

const neighborhoods = [
  'North Gate',
  'Library Road',
  'Lake View',
  'Garden Block',
  'Central Square',
  'Market Lane',
  'West End',
  'Station Road',
  'Parkside',
  'Old Town',
]

export const SHOWCASE_RESTAURANT_COUNT = 900

export type CampusBiteShowcaseRestaurant = Readonly<{
  id: string
  name: string
  cuisine: string
  category: string
  rating: number
  distanceKm: number
  image: string
  isVegetarian: boolean
}>

export const CAMPUSBITE_SHOWCASE_RESTAURANTS: readonly CampusBiteShowcaseRestaurant[] = [
  {
    id: 'campus-kitchen',
    name: 'Campus Kitchen',
    cuisine: 'Indian',
    category: 'Rice Bowls',
    rating: 4.5,
    distanceKm: 2.3,
    image: '/images/campus-kitchen.svg',
    isVegetarian: false,
  },
  {
    id: 'southside-bowl',
    name: 'Southside Bowl',
    cuisine: 'South Indian',
    category: 'Rice Bowls',
    rating: 4.6,
    distanceKm: 2.1,
    image: '/images/southside-bowl.svg',
    isVegetarian: true,
  },
  {
    id: 'mantra-canteen',
    name: 'Mantra Canteen',
    cuisine: 'Italian',
    category: 'Pizza',
    rating: 4.5,
    distanceKm: 1.8,
    image: '/images/campus-kitchen.svg',
    isVegetarian: false,
  },
  {
    id: 'campus-cafe',
    name: 'Campus Cafe',
    cuisine: 'Cafe',
    category: 'Beverages',
    rating: 4.4,
    distanceKm: 1.6,
    image: '/images/southside-bowl.svg',
    isVegetarian: true,
  },
  {
    id: 'snack-stop',
    name: 'Snack Stop',
    cuisine: 'Fast Food',
    category: 'Snacks',
    rating: 4.3,
    distanceKm: 1.9,
    image: '/images/campus-kitchen.svg',
    isVegetarian: true,
  },
]

export const SHOWCASE_RESTAURANTS: readonly ShowcaseRestaurant[] = Array.from(
  { length: SHOWCASE_RESTAURANT_COUNT },
  (_, index) => {
    const template = templates[index % templates.length]
    const neighborhoodIndex = Math.floor(index / templates.length) % neighborhoods.length
    const cycle = Math.floor(index / (templates.length * neighborhoods.length))
    const neighborhood = neighborhoods[neighborhoodIndex]
    const locationSuffix =
      index < templates.length
        ? ''
        : ` · ${neighborhood}${cycle > 0 ? ` ${cycle + 1}` : ''}`

    return {
      id: index + 1,
      name: `${template.name}${locationSuffix}`,
      cuisine: template.cuisine,
      category: template.category,
      neighborhood,
      prepMinutes: 10 + ((index * 7) % 21),
      rating: 3.6 + ((index * 7) % 14) / 10,
      reviewCount: 120 + ((index * 97) % 12_000),
      minimumOrder: index % 3 === 0 ? 100 : 0,
      deliveryFee: 20 + ((index * 11) % 61),
      isVegetarian: index % 4 !== 0,
      isFastDelivery: index % 3 !== 0,
      hasOpenSlot: index % 5 === 0,
    }
  },
)

export function filterShowcaseRestaurants(
  restaurants: readonly ShowcaseRestaurant[],
  filters: ShowcaseFilters,
): ShowcaseRestaurant[] {
  const search = filters.search.trim().toLocaleLowerCase()
  const filtered = restaurants.filter((restaurant) => {
    const matchesSearch =
      search.length === 0 ||
      `${restaurant.name} ${restaurant.cuisine} ${restaurant.category} ${restaurant.neighborhood}`
        .toLocaleLowerCase()
        .includes(search)
    const matchesCuisine =
      filters.cuisine === 'All' ||
      restaurant.cuisine === filters.cuisine ||
      restaurant.category === filters.cuisine
    const matchesVegetarian =
      !filters.vegetarianOnly || restaurant.isVegetarian
    const matchesOpenSlot =
      !filters.openSlotsOnly || restaurant.hasOpenSlot
    const matchesRating = !filters.ratingsOnly || restaurant.rating >= 4
    const matchesDeliveryFilter =
      filters.deliveryFilter === null ||
      (filters.deliveryFilter === 'minimum-order'
        ? restaurant.minimumOrder >= 100
        : restaurant.isFastDelivery)

    return (
      matchesSearch &&
      matchesCuisine &&
      matchesVegetarian &&
      matchesOpenSlot &&
      matchesRating &&
      matchesDeliveryFilter
    )
  })

  if (!filters.lowFeeFirst) return filtered
  return filtered.sort((left, right) => left.deliveryFee - right.deliveryFee)
}

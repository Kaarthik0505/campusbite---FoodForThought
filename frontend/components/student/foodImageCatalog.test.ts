import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import {
  foodCategoryImages,
  getMenuItemImageUrl,
} from './foodImageCatalog'

const seededMenuNames = [
  'Vegetable Rice Bowl',
  'Paneer Wrap',
  'Masala Dosa',
  'Idli Sambar',
  'Chole Bhature',
  'Paneer Butter Masala',
  'Dal Tadka Rice',
  'Vegetable Biryani',
  'Chicken Biryani',
  'Chicken Tikka Wrap',
  'Egg Fried Rice',
  'Aloo Paratha',
  'Samosa Pair',
  'Vada Pav',
  'Pav Bhaji',
  'Lemon Rice',
  'Curd Rice',
  'Masala Chai',
  'Mango Lassi',
  'Gulab Jamun',
  'Vegetarian Thali',
  'Paneer Kathi Roll',
  'Chicken Curry Rice',
  'Tomato Shorba',
  'Tofu Noodle Bowl',
  'Chicken Rice Bowl',
  'Vegetable Spring Rolls',
  'Chicken Dumplings',
  'Vegetable Dumplings',
  'Tofu Stir-Fry',
  'Chilli Garlic Noodles',
  'Sesame Chicken Bowl',
  'Teriyaki Tofu Bowl',
  'Korean Vegetable Bibimbap',
  'Korean Chicken Bibimbap',
  'Thai Green Curry Rice',
  'Thai Chicken Curry Rice',
  'Crispy Chilli Potatoes',
  'Veg Hakka Noodles',
  'Chicken Hakka Noodles',
  'Sweet Corn Soup',
  'Hot and Sour Soup',
  'Edamame Snack Bowl',
  'Mango Sticky Rice',
  'Sesame Cucumber Salad',
  'Veg Bao Buns',
  'Chicken Bao Buns',
  'Ginger Lemon Cooler',
]

function assertPhotoExists(imagePath: string) {
  expect(imagePath).toMatch(/^\/food-images\//)
  expect(imagePath).not.toMatch(/\.svg$/i)
  expect(existsSync(resolve(process.cwd(), 'public', imagePath.slice(1)))).toBe(true)
}

describe('food image catalog', () => {
  it('maps all seeded menu names to existing local food photos', () => {
    for (const name of seededMenuNames) {
      assertPhotoExists(getMenuItemImageUrl({ name }))
    }
  })

  it('maps every home category to a local photo', () => {
    for (const imagePath of Object.values(foodCategoryImages)) {
      assertPhotoExists(imagePath)
    }
  })

  it('uses only catalogued local photos from API image fields', () => {
    expect(
      getMenuItemImageUrl({
        name: 'Chicken Tikka Wrap',
        imageUrl: 'https://images.example.test/dish.jpg',
      }),
    ).toBe('/food-images/menu/chicken-tikka-wrap.jpg')
    expect(
      getMenuItemImageUrl({
        name: 'Chicken Tikka Wrap',
        imageUrl: '/food-images/menu/vegetable-rice-bowl.png',
      }),
    ).toBe('/food-images/menu/vegetable-rice-bowl.png')
  })
})

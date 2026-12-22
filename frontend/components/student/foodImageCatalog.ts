import type { MenuItemRead } from '@/types/api'

export const foodCategoryImages = {
  idli: '/food-images/menu/idli-sambar.png',
  'fried-rice': '/food-images/menu/egg-fried-rice.jpg',
  burger: '/food-images/burger.jpg',
  biryani: '/food-images/menu/vegetable-biryani.png',
  dosa: '/food-images/menu/masala-dosa.png',
  noodles: '/food-images/noodles.jpg',
  samosa: '/food-images/menu/samosa-pair.png',
  coffee: '/food-images/coffee.jpg',
  pizza: '/food-images/pizza.jpg',
} as const

const menuItemImages: Readonly<Record<string, string>> = {
  'aloo paratha': '/food-images/menu/aloo-paratha.jpg',
  'briyani': '/food-images/menu/vegetable-biryani.png',
  'chicken biryani': '/food-images/menu/chicken-biryani.jpg',
  'chicken curry rice': '/food-images/menu/chicken-curry-rice.jpg',
  'chicken tikka wrap': '/food-images/menu/chicken-tikka-wrap.jpg',
  'chole bhature': '/food-images/menu/chole-bhature.jpg',
  'curd rice': '/food-images/menu/curd-rice.jpg',
  'dal tadka rice': '/food-images/menu/dal-tadka-rice.jpg',
  'egg fried rice': '/food-images/menu/egg-fried-rice.jpg',
  'gulab jamun': '/food-images/menu/gulab-jamun.jpg',
  'idli sambar': '/food-images/menu/idli-sambar.png',
  'lemon rice': '/food-images/menu/lemon-rice.jpg',
  'mango lassi': '/food-images/menu/mango-lassi.png',
  'masala chai': '/food-images/menu/masala-chai.png',
  'masala dosa': '/food-images/menu/masala-dosa.png',
  'paneer butter masala': '/food-images/menu/paneer-butter-masala.png',
  'paneer kathi roll': '/food-images/menu/paneer-kathi-roll.png',
  'paneer wrap': '/food-images/menu/paneer-wrap.png',
  'pav bhaji': '/food-images/menu/pav-bhaji.png',
  'vegetable rice bowl': '/food-images/menu/vegetable-rice-bowl.png',
  'samosa pair': '/food-images/menu/samosa-pair.png',
  'vegetarian thali': '/food-images/menu/vegetarian-thali.png',
  'tomato shorba': '/food-images/menu/tomato-shorba.png',
  'vada pav': '/food-images/menu/vada-pav.png',
  'tofu noodle bowl': '/food-images/noodles.jpg',
  'chicken rice bowl': '/food-images/menu/chicken-curry-rice.jpg',
  'vegetable spring rolls': '/food-images/menu/samosa-pair.png',
  'chicken dumplings': '/food-images/menu/chicken-tikka-wrap.jpg',
  'vegetable dumplings': '/food-images/menu/samosa-pair.png',
  'tofu stir fry': '/food-images/menu/vegetable-rice-bowl.png',
  'chilli garlic noodles': '/food-images/noodles.jpg',
  'sesame chicken bowl': '/food-images/menu/chicken-curry-rice.jpg',
  'teriyaki tofu bowl': '/food-images/menu/vegetable-rice-bowl.png',
  'korean vegetable bibimbap': '/food-images/menu/vegetable-rice-bowl.png',
  'korean chicken bibimbap': '/food-images/menu/chicken-curry-rice.jpg',
  'thai green curry rice': '/food-images/menu/vegetable-rice-bowl.png',
  'thai chicken curry rice': '/food-images/menu/chicken-curry-rice.jpg',
  'crispy chilli potatoes': '/food-images/menu/pav-bhaji.png',
  'veg hakka noodles': '/food-images/noodles.jpg',
  'chicken hakka noodles': '/food-images/noodles.jpg',
  'sweet corn soup': '/food-images/menu/tomato-shorba.png',
  'hot and sour soup': '/food-images/menu/tomato-shorba.png',
  'edamame snack bowl': '/food-images/menu/vegetable-rice-bowl.png',
  'mango sticky rice': '/food-images/menu/vegetarian-thali.png',
  'sesame cucumber salad': '/food-images/menu/vegetable-rice-bowl.png',
  'veg bao buns': '/food-images/menu/paneer-kathi-roll.png',
  'chicken bao buns': '/food-images/menu/chicken-tikka-wrap.jpg',
  'ginger lemon cooler': '/food-images/menu/mango-lassi.png',
}

const localPhotoPaths = new Set([
  ...Object.values(menuItemImages),
  ...Object.values(foodCategoryImages),
])

type MenuItemImageFields = Pick<MenuItemRead, 'name'> & {
  imageUrl?: string | null
  image_url?: string | null
  photoUrl?: string | null
  photo_url?: string | null
}

function normalizeFoodName(name: string): string {
  return name
    .normalize('NFKD')
    .toLowerCase()
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
}

export function getMenuItemImageUrl(item: MenuItemImageFields): string {
  const providedLocalPath = [
    item.imageUrl,
    item.image_url,
    item.photoUrl,
    item.photo_url,
  ].find((path) => path !== undefined && path !== null && localPhotoPaths.has(path))

  if (providedLocalPath) return providedLocalPath

  return (
    menuItemImages[normalizeFoodName(item.name)] ??
    '/food-images/menu/vegetable-rice-bowl.png'
  )
}

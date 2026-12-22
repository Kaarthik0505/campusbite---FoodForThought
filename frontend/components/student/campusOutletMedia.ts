import type { RestaurantRead } from '@/types/api'

type RestaurantWithOptionalMedia = RestaurantRead & {
  imageUrl?: string | null
  image_url?: string | null
  photoUrl?: string | null
  photo_url?: string | null
}

export function getRestaurantImageUrl(
  restaurant: RestaurantRead | undefined,
): string | undefined {
  if (!restaurant) return undefined
  const media = restaurant as RestaurantWithOptionalMedia
  return [media.imageUrl, media.image_url, media.photoUrl, media.photo_url].find(
    (url) => typeof url === 'string' && url.trim().length > 0,
  )?.trim()
}

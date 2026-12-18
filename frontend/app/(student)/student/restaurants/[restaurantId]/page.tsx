'use client'

import Image from 'next/image'
import Link from 'next/link'
import { useParams } from 'next/navigation'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, MapPin } from 'lucide-react'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingState } from '@/components/common/LoadingState'
import { restaurantImageForCuisine } from '@/components/student/RestaurantCard'
import { restaurantQueryKeys, restaurantsApi } from '@/services/api/client'
import { useAuthStore } from '@/store/useAuthStore'
import type { MenuItemRead } from '@/types/api'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
})

function MenuItemCard({ item }: { item: MenuItemRead }) {
  return (
    <article
      className={`rounded-2xl border bg-card p-5 transition ${
        item.is_available
          ? 'border-[#e7e1d5] hover:border-[#c5d5c8] hover:shadow-sm'
          : 'border-border opacity-65'
      }`}
    >
      <div className="flex items-start justify-between gap-4">
        <div>
          <h3 className="font-bold tracking-tight">{item.name}</h3>
          <p className="mt-2 text-sm leading-6 text-muted">
            {item.description || 'Description not provided.'}
          </p>
        </div>
        <span className="whitespace-nowrap rounded-full bg-[#fff3e7] px-3 py-1.5 text-sm font-bold text-[#a84e22]">
          {currency.format(Number(item.price))}
        </span>
      </div>
      <div className="mt-5">
        <span
          className={`inline-flex items-center gap-2 text-xs font-bold ${
            item.is_available ? 'text-[#287047]' : 'text-muted'
          }`}
        >
          <span
            className={`size-2 rounded-full ${
              item.is_available ? 'bg-[#46a56d]' : 'bg-[#9aa3a0]'
            }`}
          />
          {item.is_available ? 'Available now' : 'Currently unavailable'}
        </span>
      </div>
    </article>
  )
}

export default function RestaurantDetailPage() {
  const params = useParams<{ restaurantId: string }>()
  const restaurantId = Number(params.restaurantId)
  const validRestaurantId = Number.isSafeInteger(restaurantId) && restaurantId > 0
  const accessToken = useAuthStore((state) => state.accessToken)
  const user = useAuthStore((state) => state.user)
  const userId = user?.id ?? null
  const campusId = user?.campus_id ?? null
  const hasAuthContext = Boolean(accessToken && userId !== null && campusId !== null)
  const restaurantQuery = useQuery({
    queryKey: restaurantQueryKeys.detail(userId, campusId, restaurantId),
    queryFn: () => {
      if (!accessToken || userId === null || campusId === null) {
        throw new Error('Sign in with a campus account to view this restaurant.')
      }
      return restaurantsApi.get(accessToken, restaurantId)
    },
    enabled: Boolean(hasAuthContext && validRestaurantId),
  })
  const menuQuery = useQuery({
    queryKey: restaurantQueryKeys.menu(userId, campusId, restaurantId),
    queryFn: () => {
      if (!accessToken || userId === null || campusId === null) {
        throw new Error('Sign in with a campus account to view this menu.')
      }
      return restaurantsApi.menu(accessToken, restaurantId)
    },
    enabled: Boolean(hasAuthContext && validRestaurantId && restaurantQuery.data),
  })

  if (!validRestaurantId) {
    return <ErrorState message="This restaurant link is not valid." />
  }
  if (restaurantQuery.isLoading) {
    return <LoadingState label="Opening the restaurant menu..." />
  }
  if (restaurantQuery.isError || !restaurantQuery.data) {
    return (
      <div className="space-y-5">
        <Link
          className="inline-flex items-center gap-2 text-sm font-semibold text-primary"
          href="/student/home"
        >
          <ArrowLeft aria-hidden="true" className="size-4" />
          Back to restaurants
        </Link>
        <ErrorState message="We couldn't find this participating restaurant." />
      </div>
    )
  }

  const restaurant = restaurantQuery.data

  return (
    <div className="space-y-8">
      <Link
        className="inline-flex items-center gap-2 text-sm font-semibold text-primary transition hover:gap-3"
        href="/student/home"
      >
        <ArrowLeft aria-hidden="true" className="size-4" />
        All restaurants
      </Link>

      <section className="grid overflow-hidden rounded-[2rem] border border-[#e7e1d5] bg-card shadow-sm md:grid-cols-[1.05fr_0.95fr]">
        <div className="relative min-h-64 bg-[#f5ead7] md:min-h-80">
          <Image
            alt={`${restaurant.cuisine_type} food illustration`}
            className="object-cover"
            fill
            priority
            sizes="(max-width: 768px) 100vw, 50vw"
            src={restaurantImageForCuisine(restaurant.cuisine_type)}
          />
        </div>
        <div className="flex flex-col justify-center p-6 sm:p-9">
          <span className="w-fit rounded-full bg-[#edf4ee] px-3 py-1.5 text-xs font-bold text-[#285c45]">
            {restaurant.cuisine_type}
          </span>
          <h1 className="mt-4 text-3xl font-bold tracking-tight sm:text-4xl">
            {restaurant.name}
          </h1>
          <p className="mt-3 text-sm leading-6 text-muted">{restaurant.description}</p>
          <p className="mt-6 inline-flex items-center gap-2 text-sm font-medium text-[#42534a]">
            <MapPin aria-hidden="true" className="size-4 text-[#c46736]" />
            Campus pickup · {restaurant.pickup_point_name}
          </p>
          <p className="mt-2 text-sm text-muted">
            {restaurant.available_menu_item_count} menu items available
          </p>
        </div>
      </section>

      <section className="space-y-5">
        <div>
          <p className="text-sm font-semibold text-[#d66d35]">FRESH PICKS</p>
          <h2 className="mt-1 text-2xl font-bold tracking-tight">Explore the menu</h2>
          <p className="mt-2 text-sm text-muted">
            Availability is shown for each item and may change.
          </p>
        </div>

        {menuQuery.isLoading ? (
          <LoadingState label="Loading menu items..." />
        ) : menuQuery.isError ? (
          <div className="space-y-4">
            <ErrorState message="We couldn't load this menu. Please try again." />
            <button
              className="rounded-full border border-border bg-card px-4 py-2 text-sm font-semibold hover:bg-white"
              onClick={() => void menuQuery.refetch()}
              type="button"
            >
              Try again
            </button>
          </div>
        ) : menuQuery.data?.length ? (
          <div className="grid gap-4 md:grid-cols-2">
            {menuQuery.data.map((item) => (
              <MenuItemCard item={item} key={item.id} />
            ))}
          </div>
        ) : (
          <div className="rounded-2xl border border-dashed border-border bg-card p-8 text-center">
            <h3 className="font-semibold">No menu items listed</h3>
            <p className="mt-2 text-sm text-muted">Please check back later.</p>
          </div>
        )}
      </section>
    </div>
  )
}

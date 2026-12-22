'use client'

import { useMemo } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError } from '@/services/api/client'
import { operationsApi } from '@/services/api/operations'
import { useAuthStore } from '@/store/useAuthStore'
import type { FleetClassConfig, FleetVehicle, VehicleType } from '@/types/api'

const classDefaults: Array<{
  vehicle_type: VehicleType
  label: string
  maximum_fleet_count: number
  minimum_vehicle_capacity: number
  maximum_vehicle_capacity: number
}> = [
  {
    vehicle_type: 'TWO_WHEELER',
    label: '2-wheeler',
    maximum_fleet_count: 4,
    minimum_vehicle_capacity: 1,
    maximum_vehicle_capacity: 8,
  },
  {
    vehicle_type: 'MINI_TRUCK',
    label: 'Mini truck',
    maximum_fleet_count: 2,
    minimum_vehicle_capacity: 9,
    maximum_vehicle_capacity: 25,
  },
  {
    vehicle_type: 'CARGO_VAN',
    label: 'Cargo vehicle',
    maximum_fleet_count: 2,
    minimum_vehicle_capacity: 26,
    maximum_vehicle_capacity: 60,
  },
]

function errorText(error: unknown): string {
  return error instanceof ApiError && typeof error.detail === 'string'
    ? error.detail
    : 'The fleet setting could not be saved.'
}

function numberField(form: HTMLFormElement, name: string): number {
  return Number(new FormData(form).get(name))
}

export function FleetConfigurationPanel() {
  const accessToken = useAuthStore((state) => state.accessToken)
  const queryClient = useQueryClient()
  const queryKey = ['operations', 'fleet']
  const classesQuery = useQuery({
    queryKey: [...queryKey, 'classes'],
    queryFn: () => operationsApi.fleetClasses(accessToken as string),
    enabled: Boolean(accessToken),
  })
  const vehiclesQuery = useQuery({
    queryKey: [...queryKey, 'vehicles'],
    queryFn: () => operationsApi.fleetVehicles(accessToken as string),
    enabled: Boolean(accessToken),
  })
  const campusesQuery = useQuery({
    queryKey: [...queryKey, 'campuses'],
    queryFn: () => operationsApi.fleetCampuses(accessToken as string),
    enabled: Boolean(accessToken),
  })
  const menuItemsQuery = useQuery({
    queryKey: [...queryKey, 'menu-items'],
    queryFn: () => operationsApi.fleetMenuItems(accessToken as string),
    enabled: Boolean(accessToken),
  })
  const configuredTypes = useMemo(
    () => new Set((classesQuery.data ?? []).map((config) => config.vehicle_type)),
    [classesQuery.data],
  )
  const refreshFleet = () => {
    void queryClient.invalidateQueries({ queryKey })
    void queryClient.invalidateQueries({ queryKey: ['operations', 'overview'] })
  }
  const updateClass = useMutation({
    mutationFn: ({
      vehicleType,
      values,
    }: {
      vehicleType: FleetClassConfig['vehicle_type']
      values: {
        maximum_fleet_count: number
        minimum_vehicle_capacity: number
        maximum_vehicle_capacity: number
      }
    }) => operationsApi.updateFleetClass(accessToken as string, vehicleType, values),
    onSuccess: refreshFleet,
  })
  const createClass = useMutation({
    mutationFn: (values: {
      vehicle_type: FleetClassConfig['vehicle_type']
      maximum_fleet_count: number
      minimum_vehicle_capacity: number
      maximum_vehicle_capacity: number
    }) => operationsApi.createFleetClass(accessToken as string, values),
    onSuccess: refreshFleet,
  })
  const createVehicle = useMutation({
    mutationFn: (values: {
      code: string
      name: string
      vehicle_type: FleetVehicle['vehicle_type']
      campus_id: number
      min_item_capacity: number
      max_item_capacity: number
    }) => operationsApi.createFleetVehicle(accessToken as string, values),
    onSuccess: refreshFleet,
  })
  const updateVehicle = useMutation({
    mutationFn: ({
      vehicleId,
      values,
    }: {
      vehicleId: number
      values: {
        min_item_capacity: number
        max_item_capacity: number
        is_active: boolean
        is_operational: boolean
      }
    }) => operationsApi.updateFleetVehicle(accessToken as string, vehicleId, values),
    onSuccess: refreshFleet,
  })
  const updateItemLoad = useMutation({
    mutationFn: ({
      menuItemId,
      loadUnits,
    }: {
      menuItemId: number
      loadUnits: number
    }) => operationsApi.updateMenuItemLoad(accessToken as string, menuItemId, loadUnits),
    onSuccess: refreshFleet,
  })

  if (
    classesQuery.isLoading ||
    vehiclesQuery.isLoading ||
    campusesQuery.isLoading ||
    menuItemsQuery.isLoading
  ) {
    return <p className="text-sm text-swiggy-muted">Loading fleet configuration…</p>
  }
  if (
    classesQuery.isError ||
    vehiclesQuery.isError ||
    campusesQuery.isError ||
    menuItemsQuery.isError
  ) {
    return (
      <p className="text-sm text-red-700" role="alert">
        Fleet configuration could not be loaded. Refresh and try again.
      </p>
    )
  }

  const classes = classesQuery.data ?? []
  const vehicles = vehiclesQuery.data ?? []
  const campuses = campusesQuery.data ?? []
  const menuItems = menuItemsQuery.data ?? []
  const mutationError =
    updateClass.error ?? createClass.error ?? createVehicle.error ?? updateVehicle.error ?? updateItemLoad.error

  return (
    <div className="space-y-6">
      {mutationError ? (
        <p className="text-sm text-red-700" role="alert">
          {errorText(mutationError)}
        </p>
      ) : null}

      <section>
        <h3 className="text-sm font-bold text-swiggy-ink">Vehicle class limits</h3>
        <p className="mt-1 text-xs text-swiggy-muted">
          Counts are global across campuses. Capacity uses abstract load units, not weight or volume.
        </p>
        <div className="mt-3 grid gap-3 lg:grid-cols-3">
          {classDefaults.map((defaults) => {
            const config = classes.find((item) => item.vehicle_type === defaults.vehicle_type)
            return (
              <form
                className="space-y-3 rounded-xl border border-swiggy-border bg-swiggy-canvas p-4"
                key={defaults.vehicle_type}
                onSubmit={(event) => {
                  event.preventDefault()
                  const form = event.currentTarget
                  const values = {
                    maximum_fleet_count: numberField(form, 'maximum_fleet_count'),
                    minimum_vehicle_capacity: numberField(form, 'minimum_vehicle_capacity'),
                    maximum_vehicle_capacity: numberField(form, 'maximum_vehicle_capacity'),
                  }
                  if (config) {
                    updateClass.mutate({ vehicleType: defaults.vehicle_type, values })
                  } else {
                    createClass.mutate({
                      vehicle_type: defaults.vehicle_type,
                      ...values,
                    })
                  }
                }}
              >
                <h4 className="font-bold">{defaults.label}</h4>
                <p className="text-xs text-swiggy-muted">
                  Active inventory: {config?.active_vehicle_count ?? 0} /{' '}
                  {config?.maximum_fleet_count ?? 0} · available:{' '}
                  {config?.available_vehicle_count ?? 0}
                </p>
                <label className="block text-xs">
                  Maximum active vehicles
                  <input
                    className="mt-1 w-full rounded border border-swiggy-border px-2 py-1"
                    defaultValue={config?.maximum_fleet_count ?? defaults.maximum_fleet_count}
                    min={config?.active_vehicle_count ?? 0}
                    name="maximum_fleet_count"
                    required
                    type="number"
                  />
                </label>
                <div className="grid grid-cols-2 gap-2">
                  <label className="text-xs">
                    Minimum load units
                    <input
                      className="mt-1 w-full rounded border border-swiggy-border px-2 py-1"
                      defaultValue={
                        config?.minimum_vehicle_capacity ?? defaults.minimum_vehicle_capacity
                      }
                      min={1}
                      name="minimum_vehicle_capacity"
                      required
                      type="number"
                    />
                  </label>
                  <label className="text-xs">
                    Maximum load units
                    <input
                      className="mt-1 w-full rounded border border-swiggy-border px-2 py-1"
                      defaultValue={
                        config?.maximum_vehicle_capacity ?? defaults.maximum_vehicle_capacity
                      }
                      min={1}
                      name="maximum_vehicle_capacity"
                      required
                      type="number"
                    />
                  </label>
                </div>
                <button
                  className="rounded-lg bg-swiggy-orange px-3 py-2 text-xs font-bold text-white disabled:opacity-50"
                  disabled={updateClass.isPending || createClass.isPending}
                  type="submit"
                >
                  {config ? 'Save class limits' : 'Configure class'}
                </button>
              </form>
            )
          })}
        </div>
      </section>

      <section>
        <h3 className="text-sm font-bold text-swiggy-ink">Fleet inventory</h3>
        <form
          className="mt-3 grid gap-2 rounded-xl border border-swiggy-border bg-swiggy-canvas p-4 sm:grid-cols-2 lg:grid-cols-6"
          onSubmit={(event) => {
            event.preventDefault()
            const form = event.currentTarget
            const data = new FormData(form)
            createVehicle.mutate({
              code: String(data.get('code')).trim(),
              name: String(data.get('name')).trim(),
              vehicle_type: String(data.get('vehicle_type')) as FleetVehicle['vehicle_type'],
              campus_id: Number(data.get('campus_id')),
              min_item_capacity: numberField(form, 'min_item_capacity'),
              max_item_capacity: numberField(form, 'max_item_capacity'),
            })
            form.reset()
          }}
        >
          <label className="text-xs">
            Vehicle code
            <input className="mt-1 w-full rounded border px-2 py-1" maxLength={32} name="code" required />
          </label>
          <label className="text-xs">
            Display name
            <input className="mt-1 w-full rounded border px-2 py-1" maxLength={160} name="name" required />
          </label>
          <label className="text-xs">
            Class
            <select className="mt-1 w-full rounded border px-2 py-1" name="vehicle_type" required>
              {classDefaults
                .filter((item) => configuredTypes.has(item.vehicle_type))
                .map((item) => (
                  <option key={item.vehicle_type} value={item.vehicle_type}>
                    {item.label}
                  </option>
                ))}
            </select>
          </label>
          <label className="text-xs">
            Campus
            <select className="mt-1 w-full rounded border px-2 py-1" name="campus_id" required>
              {campuses.map((campus) => (
                <option key={campus.id} value={campus.id}>
                  {campus.name}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs">
            Minimum load
            <input className="mt-1 w-full rounded border px-2 py-1" min={1} name="min_item_capacity" required type="number" />
          </label>
          <label className="text-xs">
            Maximum load
            <input className="mt-1 w-full rounded border px-2 py-1" min={1} name="max_item_capacity" required type="number" />
          </label>
          <button
            className="rounded-lg bg-swiggy-orange px-3 py-2 text-xs font-bold text-white disabled:opacity-50 sm:col-span-2 lg:col-span-6"
            disabled={
              createVehicle.isPending ||
              campuses.length === 0 ||
              !classDefaults.some((item) => configuredTypes.has(item.vehicle_type))
            }
            type="submit"
          >
            Add vehicle
          </button>
        </form>
        {vehicles.length === 0 ? (
          <p className="mt-3 text-sm text-swiggy-muted">No fleet vehicles have been configured.</p>
        ) : (
          <div className="mt-3 grid gap-3 lg:grid-cols-2">
            {vehicles.map((vehicle) => (
              <form
                className="grid gap-2 rounded-xl border border-swiggy-border bg-white p-4 sm:grid-cols-2"
                key={vehicle.id}
                onSubmit={(event) => {
                  event.preventDefault()
                  const form = event.currentTarget
                  const data = new FormData(form)
                  updateVehicle.mutate({
                    vehicleId: vehicle.id,
                    values: {
                      min_item_capacity: numberField(form, 'min_item_capacity'),
                      max_item_capacity: numberField(form, 'max_item_capacity'),
                      is_active: data.get('is_active') === 'on',
                      is_operational: data.get('is_operational') === 'on',
                    },
                  })
                }}
              >
                <div className="sm:col-span-2">
                  <p className="font-bold">{vehicle.name}</p>
                  <p className="text-xs text-swiggy-muted">
                    {vehicle.code} · {vehicle.vehicle_type} · campus {vehicle.campus_id} ·{' '}
                    {vehicle.is_available ? 'Available' : 'Reserved'}
                  </p>
                </div>
                <label className="text-xs">
                  Minimum load
                  <input className="mt-1 w-full rounded border px-2 py-1" defaultValue={vehicle.min_item_capacity} min={1} name="min_item_capacity" required type="number" />
                </label>
                <label className="text-xs">
                  Maximum load
                  <input className="mt-1 w-full rounded border px-2 py-1" defaultValue={vehicle.max_item_capacity} min={1} name="max_item_capacity" required type="number" />
                </label>
                <label className="flex items-center gap-2 text-xs">
                  <input defaultChecked={vehicle.is_active} name="is_active" type="checkbox" />
                  Active in fleet
                </label>
                <label className="flex items-center gap-2 text-xs">
                  <input defaultChecked={vehicle.is_operational} name="is_operational" type="checkbox" />
                  Operational
                </label>
                <button className="rounded-lg border border-swiggy-border px-3 py-2 text-xs font-bold sm:col-span-2" type="submit">
                  Save vehicle
                </button>
              </form>
            ))}
          </div>
        )}
      </section>

      <section>
        <h3 className="text-sm font-bold text-swiggy-ink">Menu item load mapping</h3>
        <p className="mt-1 text-xs text-swiggy-muted">
          New orders snapshot this value. Updating a menu item never changes an existing order’s load.
        </p>
        {menuItems.length === 0 ? (
          <p className="mt-3 text-sm text-swiggy-muted">No menu items are available to configure.</p>
        ) : (
          <div className="mt-3 max-h-80 space-y-2 overflow-auto">
            {menuItems.map((item) => (
              <form
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-swiggy-border bg-white px-3 py-2"
                key={item.id}
                onSubmit={(event) => {
                  event.preventDefault()
                  const form = event.currentTarget
                  updateItemLoad.mutate({
                    menuItemId: item.id,
                    loadUnits: numberField(form, 'load_units'),
                  })
                }}
              >
                <div>
                  <p className="text-sm font-semibold">{item.name}</p>
                  <p className="text-xs text-swiggy-muted">{item.restaurant_name}</p>
                </div>
                <label className="text-xs">
                  Load units per item
                  <input className="ml-2 w-20 rounded border px-2 py-1" defaultValue={item.load_units} min={1} name="load_units" required type="number" />
                </label>
                <button className="rounded-lg border border-swiggy-border px-3 py-2 text-xs font-bold" type="submit">
                  Save
                </button>
              </form>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}

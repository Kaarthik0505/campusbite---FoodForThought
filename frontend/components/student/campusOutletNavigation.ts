export function getCampusOutletHref(slotId: number, outletId: number): string {
  const search = new URLSearchParams({
    slotId: String(slotId),
    outletId: String(outletId),
  })
  return `/student/outlets?${search.toString()}`
}

export function getCampusOutletDirectoryHref(outletId: number): string {
  const search = new URLSearchParams({ outletId: String(outletId) })
  return `/student/outlets?${search.toString()}`
}

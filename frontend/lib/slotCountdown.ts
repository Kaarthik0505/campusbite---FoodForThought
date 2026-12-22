export function formatRemainingTime(expiresAt: string, now: number | null): string {
  if (now === null) return '--'
  const expiry = new Date(expiresAt).getTime()
  if (!Number.isFinite(expiry)) return 'Unavailable'
  const remainingSeconds = Math.max(0, Math.floor((expiry - now) / 1000))
  if (!remainingSeconds) return 'Closed'
  const minutes = Math.floor(remainingSeconds / 60)
  const seconds = remainingSeconds % 60
  return `${minutes}m ${seconds.toString().padStart(2, '0')}s`
}

/** Display helpers. Money arrives as a decimal string and is only ever displayed here. */

export interface FormatOptions {
  /** Defaults to the visitor's own locale. */
  locale?: string
  /** Defaults to the visitor's own time zone. */
  timeZone?: string
}

/** Stub: specified by format.test.ts. */
export function formatMoney(_amount: string, _options: FormatOptions = {}): string {
  return ''
}

export function formatPrice(price: string, { locale }: FormatOptions = {}): string {
  const amount = Number(price)
  if (amount === 0) return 'Free'
  return new Intl.NumberFormat(locale ?? 'en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: 2,
  }).format(amount)
}

export function formatDateTime(iso: string, { locale, timeZone }: FormatOptions = {}): string {
  return new Intl.DateTimeFormat(locale, {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZone,
  }).format(new Date(iso))
}

export interface Availability {
  label: string
  tone: 'open' | 'low' | 'closed'
}

const FEW_SEATS = 10

export function availability(
  event: { seats_available: number; is_bookable: boolean; starts_at: string },
  now: Date = new Date(),
): Availability {
  if (new Date(event.starts_at) <= now) return { label: 'Already started', tone: 'closed' }
  if (event.seats_available === 0) return { label: 'Sold out', tone: 'closed' }
  if (!event.is_bookable) return { label: 'Not available', tone: 'closed' }
  const seats = event.seats_available === 1 ? 'seat' : 'seats'
  if (event.seats_available <= FEW_SEATS) {
    return { label: `Only ${event.seats_available} ${seats} left`, tone: 'low' }
  }
  return { label: `${event.seats_available} ${seats} left`, tone: 'open' }
}

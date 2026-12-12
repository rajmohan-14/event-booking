/** Display helpers. Money arrives as a decimal string and is only ever displayed here. */

export interface FormatOptions {
  /** Defaults to the visitor's own locale. */
  locale?: string
  /** Defaults to the visitor's own time zone. */
  timeZone?: string
}

/** An amount of money (revenue, a total): zero is ₹0.00. */
export function formatMoney(amount: string, { locale }: FormatOptions = {}): string {
  return new Intl.NumberFormat(locale ?? 'en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: 2,
  }).format(Number(amount))
}

/** A ticket price: zero means the event is free. */
export function formatPrice(price: string, options: FormatOptions = {}): string {
  return Number(price) === 0 ? 'Free' : formatMoney(price, options)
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

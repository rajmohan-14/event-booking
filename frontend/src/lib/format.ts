/** Stub: specified by format.test.ts. */
export interface FormatOptions {
  locale?: string
  timeZone?: string
}
export function formatPrice(_price: string, _options: FormatOptions = {}): string {
  return ''
}
export function formatDateTime(_iso: string, _options: FormatOptions = {}): string {
  return ''
}
export interface Availability {
  label: string
  tone: 'open' | 'low' | 'closed'
}
export function availability(
  _event: { seats_available: number; is_bookable: boolean; starts_at: string },
  _now: Date = new Date(),
): Availability {
  return { label: '', tone: 'open' }
}

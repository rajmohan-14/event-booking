/** Conversions between form inputs (local wall-clock time) and API timestamps (with offset). */

/** "2027-01-11" -> the start of that day in the visitor's time zone, as ISO with offset. */
export function startOfDay(date: string): string {
  return new Date(`${date}T00:00:00`).toISOString()
}

/** "2027-01-11" -> the last millisecond of that day in the visitor's time zone. */
export function endOfDay(date: string): string {
  return new Date(`${date}T23:59:59.999`).toISOString()
}

/** A datetime-local value ("2027-01-11T19:30") -> ISO with offset (UTC). */
export function localInputToIso(value: string): string {
  return new Date(value).toISOString()
}

/** ISO timestamp -> a datetime-local value in the visitor's time zone. */
export function isoToLocalInput(iso: string): string {
  const date = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

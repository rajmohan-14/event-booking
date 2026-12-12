/** Query keys, shared so a change in one place can refresh the data it affects. */
export const keys = {
  events: ['events'] as const,
  event: (id: string) => ['event', id] as const,
  bookings: ['bookings'] as const,
  admin: ['admin'] as const,
}

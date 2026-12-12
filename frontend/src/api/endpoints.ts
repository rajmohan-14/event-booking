/** One function per backend operation (docs/frontend-api-guide.md, section 4). */
import { api } from './client'
import type {
  AdminSummary,
  AuthResponse,
  Booking,
  BookingView,
  Event,
  EventCreate,
  EventSearch,
  EventUpdate,
  EventWithSales,
  LoginRequest,
  Page,
  RegisterRequest,
  User,
} from './types'

/** ?a=1&b=x, leaving out empty values. */
export function queryString(params: object): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') search.set(key, String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

export const auth = {
  me: () => api<User>('/api/auth/me'),
  login: (body: LoginRequest) => api<AuthResponse>('/api/auth/login', { method: 'POST', body }),
  register: (body: RegisterRequest) => api<AuthResponse>('/api/auth/register', { method: 'POST', body }),
  logout: () => api<undefined>('/api/auth/logout', { method: 'POST' }),
}

export const events = {
  list: (params: { page?: number; page_size?: number }) =>
    api<Page<Event>>(`/api/events${queryString(params)}`),
  search: (params: EventSearch) => api<Page<Event>>(`/api/events/search${queryString(params)}`),
  get: (id: string) => api<Event>(`/api/events/${id}`),
  create: (body: EventCreate) => api<Event>('/api/events', { method: 'POST', body }),
  update: (id: string, body: EventUpdate) => api<Event>(`/api/events/${id}`, { method: 'PUT', body }),
  remove: (id: string) => api<undefined>(`/api/events/${id}`, { method: 'DELETE' }),
  addSeats: (id: string, seats: number) =>
    api<Event>(`/api/events/${id}/add-seats`, { method: 'POST', body: { seats } }),
}

export const bookings = {
  /** The key makes a retried click return the same booking instead of a second one. */
  book: (eventId: string, tickets: number, idempotencyKey: string) =>
    api<Booking>(`/api/events/${eventId}/book`, {
      method: 'POST',
      body: { tickets },
      headers: { 'Idempotency-Key': idempotencyKey },
    }),
  mine: (params: { view?: BookingView; page?: number; page_size?: number }) =>
    api<Page<Booking>>(`/api/bookings/me${queryString(params)}`),
  get: (id: string) => api<Booking>(`/api/bookings/${id}`),
  cancel: (id: string) => api<Booking>(`/api/bookings/${id}/cancel`, { method: 'POST' }),
}

export const admin = {
  summary: () => api<AdminSummary>('/api/admin/summary'),
  events: (params: { page?: number; page_size?: number }) =>
    api<Page<EventWithSales>>(`/api/admin/events${queryString(params)}`),
}

/** API-shaped test data, copied from real responses (docs/frontend-api-guide.md). */
import { http, HttpResponse } from 'msw'
import type { Booking, Event, Page, User } from '../api/types'

export const customer: User = {
  id: '6f9a3c1e-0000-4000-8000-000000000001',
  email: 'raj@example.com',
  full_name: 'Raj Mohan',
  role: 'customer',
  created_at: '2026-12-12T04:22:00Z',
}

export const adminUser: User = { ...customer, id: '6f9a3c1e-0000-4000-8000-000000000002', email: 'admin@example.com', full_name: 'Asha Admin', role: 'admin' }

export function makeEvent(overrides: Partial<Event> = {}): Event {
  return {
    id: '863bee25-6c04-488d-bf57-5e2e6c8ae69a',
    code: 'JAZZ-2027',
    name: 'Jazz on the Terrace',
    venue: 'The Foundry, Mumbai',
    category: 'concert',
    description: 'An evening of jazz.',
    starts_at: '2027-01-11T14:00:00Z',
    ticket_price: '499.00',
    total_seats: 120,
    seats_available: 120,
    is_bookable: true,
    ...overrides,
  }
}

export function makeBooking(overrides: Partial<Booking> = {}): Booking {
  return {
    id: '564fe0bf-e86b-4da5-b23d-ddf0fd70eabb',
    event: {
      id: '863bee25-6c04-488d-bf57-5e2e6c8ae69a',
      code: 'JAZZ-2027',
      name: 'Jazz on the Terrace',
      venue: 'The Foundry, Mumbai',
      category: 'concert',
      starts_at: '2027-01-11T14:00:00Z',
    },
    tickets: 2,
    unit_price: '499.00',
    total_price: '998.00',
    status: 'confirmed',
    booked_at: '2026-12-12T04:22:00Z',
    cancelled_at: null,
    can_cancel: true,
    ...overrides,
  }
}

export function page<T>(items: T[], extra: Partial<Page<T>> = {}): Page<T> {
  return { items, page: 1, page_size: 20, total: items.length, ...extra }
}

export function problem(status: number, code: string, detail: string, errors?: unknown[]) {
  return HttpResponse.json(
    { type: 'about:blank', title: 'Error', status, detail, code, request_id: 'req-test', ...(errors ? { errors } : {}) },
    { status, headers: { 'Content-Type': 'application/problem+json' } },
  )
}

/** GET /api/auth/me as the given user, or 401 when signed out. */
export function signedInAs(user: User | null) {
  return http.get('/api/auth/me', () =>
    user ? HttpResponse.json(user) : problem(401, 'NOT_AUTHENTICATED', 'Sign in to access this resource.'),
  )
}

export const cookieNames = http.get('/api/auth/cookie-names', () =>
  HttpResponse.json({ access_token: '__Host-access_token', csrf_token: '__Host-csrf_token' }),
)

export function authResponse(user: User) {
  return { access_token: 'token', token_type: 'bearer', expires_in: 3600, user }
}

/** GET /api/events with these events (the unfiltered list). */
export function listedEvents(items: Event[] = []) {
  return http.get('/api/events', () => HttpResponse.json(page(items)))
}

export function makeEventWithSales(overrides: Partial<import('../api/types').EventWithSales> = {}) {
  return { ...makeEvent(), seats_sold: 12, revenue: '5988.00', is_deleted: false, ...overrides }
}

export const adminSummary = {
  revenue: '5988.00',
  tickets_sold: 12,
  confirmed_bookings: 5,
  cancelled_bookings: 1,
  upcoming_events: 3,
  upcoming_capacity: 300,
  upcoming_seats_available: 288,
}

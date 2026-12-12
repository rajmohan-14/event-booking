/** Friendly names for the generated API types (src/api/schema.ts, from /openapi.json). */
import type { components } from './schema'

type Schemas = components['schemas']

export type User = Schemas['UserResponse']
export type AuthResponse = Schemas['AuthResponse']
export type LoginRequest = Schemas['LoginRequest']
export type RegisterRequest = Schemas['RegisterRequest']
export type Event = Schemas['EventResponse']
export type EventWithSales = Schemas['EventWithSales']
export type EventCreate = Schemas['EventCreate']
export type EventUpdate = Schemas['EventUpdate']
export type Category = Schemas['Category']
export type Booking = Schemas['BookingResponse']
export type AdminSummary = Schemas['AdminSummary']

export interface Page<T> {
  items: T[]
  page: number
  page_size: number
  total: number
}

export const CATEGORIES: readonly Category[] = [
  'concert',
  'conference',
  'sports',
  'theatre',
  'comedy',
  'workshop',
] as const

export type BookingView = 'upcoming' | 'past' | 'cancelled'
export type SortOrder = 'starts_at' | '-starts_at' | 'ticket_price' | '-ticket_price'

export interface EventSearch {
  name?: string
  venue?: string
  category?: Category
  date_from?: string
  date_to?: string
  min_price?: string
  max_price?: string
  sort?: SortOrder
  page?: number
  page_size?: number
}

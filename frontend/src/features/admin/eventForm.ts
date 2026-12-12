import { z } from 'zod'
import { CATEGORIES, type Category, type Event, type EventCreate, type EventUpdate } from '../../api/types'
import { isoToLocalInput, localInputToIso } from '../../lib/dates'

const DEMO_PREFIX = 'DEMO-'
const RESERVED = 'Codes starting with DEMO- are reserved for demo events.'
const KEEP_DEMO = 'This is a demo event, so its code must start with DEMO-.'

/** As the server decides it: trimmed and upper-cased before the prefix check. */
function isDemoCode(code: string): boolean {
  return code.trim().toUpperCase().startsWith(DEMO_PREFIX)
}

const codeFormat = z
  .string()
  .trim()
  .regex(/^[A-Za-z0-9-]{3,32}$/, 'Use 3 to 32 letters, digits or hyphens.')

/** The event form, with the same limits the API enforces (ADR-021, frontend-api-guide). */
export const eventFormSchema = z.object({
  // Only the demo seed creates DEMO- events (ADR-024).
  code: codeFormat.refine((c) => !isDemoCode(c), RESERVED),
  name: z.string().trim().min(1, 'Enter a name.').max(200, 'Use at most 200 characters.'),
  venue: z.string().trim().min(1, 'Enter a venue.').max(200, 'Use at most 200 characters.'),
  category: z.enum(CATEGORIES as [Category, ...Category[]], { message: 'Choose a category.' }),
  description: z.string().trim().max(2000, 'Use at most 2000 characters.'),
  starts_at: z
    .string()
    .min(1, 'Choose the date and time.')
    .refine((v) => new Date(v).getTime() > Date.now(), 'The start time must be in the future.'),
  ticket_price: z
    .string()
    .trim()
    .regex(/^\d{1,8}(\.\d{1,2})?$/, 'Enter a price like 499 or 499.50.'),
  seats_available: z
    .string()
    .trim()
    .regex(/^\d+$/, 'Enter a whole number of seats.')
    .refine((v) => Number(v) >= 1 && Number(v) <= 100_000, 'Use 1 to 100000 seats.'),
})

export type EventFormValues = z.infer<typeof eventFormSchema>

export const EVENT_FIELDS = [
  'code',
  'name',
  'venue',
  'category',
  'description',
  'starts_at',
  'ticket_price',
  'seats_available',
] as const

export function emptyEventForm(): EventFormValues {
  return {
    code: '',
    name: '',
    venue: '',
    category: 'concert',
    description: '',
    starts_at: '',
    ticket_price: '',
    seats_available: '',
  }
}

export function eventToForm(event: Event): EventFormValues {
  return {
    code: event.code,
    name: event.name,
    venue: event.venue,
    category: event.category as Category,
    description: event.description ?? '',
    starts_at: isoToLocalInput(event.starts_at),
    ticket_price: event.ticket_price,
    seats_available: String(event.seats_available),
  }
}

function common(values: EventFormValues): EventUpdate {
  return {
    code: values.code.trim(),
    name: values.name.trim(),
    venue: values.venue.trim(),
    category: values.category,
    description: values.description.trim() || null,
    starts_at: localInputToIso(values.starts_at),
    ticket_price: values.ticket_price.trim(),
  }
}

export function toCreateBody(values: EventFormValues): EventCreate {
  return { ...common(values), seats_available: Number(values.seats_available) }
}

/** Updates never carry seats: they change only through "Add seats" (a PUT with them is a 422). */
export function toUpdateBody(values: EventFormValues): EventUpdate {
  return common(values)
}

/**
 * The edit form for an event whose current code is `currentCode`. A code never crosses the DEMO-
 * line (ADR-024), as the server enforces: a demo event keeps a DEMO- code, so the demo reset
 * still finds it, and an ordinary event never takes one. Editing never sends seats, so a
 * sold-out event (0 seats) can still be edited.
 */
export function eventEditSchema(currentCode: string) {
  const demo = isDemoCode(currentCode)
  return eventFormSchema.extend({
    code: codeFormat.refine((c) => isDemoCode(c) === demo, demo ? KEEP_DEMO : RESERVED),
    seats_available: z.string(),
  })
}

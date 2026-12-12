import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import type { EventWithSales } from '../api/types'
import {
  adminSummary,
  adminUser,
  cookieNames,
  customer,
  makeEvent,
  makeEventWithSales,
  page,
  problem,
  signedInAs,
} from '../test/fixtures'
import { renderApp } from '../test/render'
import { server } from '../test/server'

function adminData(items: EventWithSales[] = [makeEventWithSales()]) {
  server.use(
    signedInAs(adminUser),
    cookieNames,
    http.get('/api/admin/summary', () => HttpResponse.json(adminSummary)),
    http.get('/api/admin/events', () => HttpResponse.json(page(items))),
  )
}

function row(name: string) {
  return screen.getByText(name, { selector: 'div' }).closest('tr')!
}

/** A datetime-local value a week from now. */
function nextWeek(): string {
  const d = new Date(Date.now() + 7 * 24 * 3600 * 1000)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T19:30`
}

describe('admin area', () => {
  it('is closed to customers', async () => {
    server.use(signedInAs(customer))

    renderApp('/admin')

    expect(await screen.findByRole('heading', { name: 'Admins only' })).toBeInTheDocument()
  })

  it('shows the sales summary and every event with what it sold', async () => {
    adminData([
      makeEventWithSales(),
      makeEventWithSales({ id: 'gone', name: 'Old Show', code: 'OLD-1', is_deleted: true, seats_sold: 0, revenue: '0.00' }),
    ])

    renderApp('/admin')

    expect(await screen.findByText('₹5,988.00', { selector: 'dd' })).toBeInTheDocument()
    expect(screen.getByText('288 of 300')).toBeInTheDocument()
    const jazz = row('Jazz on the Terrace')
    expect(within(jazz).getByText('12 / 120')).toBeInTheDocument()
    expect(within(row('Old Show')).getByText('Deleted')).toBeInTheDocument()
    expect(within(row('Old Show')).getByText('₹0.00')).toBeInTheDocument() // revenue, not "Free"
    expect(within(row('Old Show')).queryByRole('link', { name: /Edit/ })).not.toBeInTheDocument()
  })

  it('adds seats to an event', async () => {
    adminData()
    let body: unknown = null
    server.use(
      http.post('/api/events/:id/add-seats', async ({ request }) => {
        body = await request.json()
        return HttpResponse.json(makeEvent({ seats_available: 125, total_seats: 125 }))
      }),
    )
    renderApp('/admin')
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Add seats to Jazz on the Terrace' }))
    const input = screen.getByLabelText('Seats to add')
    await user.clear(input)
    await user.type(input, '5')
    await user.click(screen.getByRole('button', { name: 'Add' }))

    expect(await screen.findByRole('status')).toHaveTextContent('125 now available')
    expect(body).toEqual({ seats: 5 })
  })

  it('deletes an event after confirmation', async () => {
    adminData()
    let deleted = ''
    server.use(
      http.delete('/api/events/:id', ({ params }) => {
        deleted = String(params.id)
        return new HttpResponse(null, { status: 204 })
      }),
    )
    renderApp('/admin')
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Delete Jazz on the Terrace' }))
    await user.click(screen.getByRole('button', { name: 'Yes, delete' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Deleted Jazz on the Terrace')
    expect(deleted).toBe(makeEvent().id)
  })

  it('creates an event and returns to the admin page', async () => {
    adminData()
    let body: Record<string, unknown> = {}
    server.use(
      http.post('/api/events', async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>
        return HttpResponse.json(makeEvent({ name: 'Rooftop Jazz', code: 'ROOF-27' }), { status: 201 })
      }),
    )
    const app = renderApp('/admin/events/new')
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Event code'), 'roof-27')
    await user.selectOptions(screen.getByLabelText('Category'), 'concert')
    await user.type(screen.getByLabelText('Name'), 'Rooftop Jazz')
    await user.type(screen.getByLabelText('Venue'), 'Skyline, Pune')
    await user.type(screen.getByLabelText('Starts at'), nextWeek())
    await user.type(screen.getByLabelText('Ticket price (₹)'), '650')
    await user.type(screen.getByLabelText('Seats'), '80')
    await user.click(screen.getByRole('button', { name: 'Create event' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Created Rooftop Jazz (ROOF-27).')
    expect(app.location().pathname).toBe('/admin')
    expect(body).toMatchObject({ code: 'roof-27', name: 'Rooftop Jazz', venue: 'Skyline, Pune', category: 'concert', ticket_price: '650', seats_available: 80, description: null })
    expect(new Date(body.starts_at as string).toISOString()).toBe(body.starts_at)
  })

  it('checks the form before sending it', async () => {
    adminData()
    renderApp('/admin/events/new')
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Event code'), 'x')
    await user.type(screen.getByLabelText('Ticket price (₹)'), '12.345')
    await user.click(screen.getByRole('button', { name: 'Create event' }))

    expect(await screen.findByText('Use 3 to 32 letters, digits or hyphens.')).toBeInTheDocument()
    expect(screen.getByText('Enter a name.')).toBeInTheDocument()
    expect(screen.getByText('Choose the date and time.')).toBeInTheDocument()
    expect(screen.getByText('Enter a price like 499 or 499.50.')).toBeInTheDocument()
    expect(screen.getByText('Enter a whole number of seats.')).toBeInTheDocument()
  })

  it('shows a taken code next to the code field', async () => {
    adminData()
    server.use(http.post('/api/events', () => problem(409, 'EVENT_CODE_TAKEN', 'Another event already uses this code.')))
    renderApp('/admin/events/new')
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Event code'), 'JAZZ-2027')
    await user.type(screen.getByLabelText('Name'), 'Copy')
    await user.type(screen.getByLabelText('Venue'), 'Somewhere')
    await user.type(screen.getByLabelText('Starts at'), nextWeek())
    await user.type(screen.getByLabelText('Ticket price (₹)'), '100')
    await user.type(screen.getByLabelText('Seats'), '10')
    await user.click(screen.getByRole('button', { name: 'Create event' }))

    expect(await screen.findByText('Another event already uses this code.')).toBeInTheDocument()
    expect(screen.getByLabelText('Event code')).toHaveAttribute('aria-invalid', 'true')
  })

  it('edits an event without sending seats, even when it is sold out', async () => {
    const soldOut = makeEvent({ seats_available: 0, is_bookable: false, starts_at: new Date(Date.now() + 9 * 86400_000).toISOString() })
    adminData()
    let body: Record<string, unknown> = {}
    server.use(
      http.get(`/api/events/${soldOut.id}`, () => HttpResponse.json(soldOut)),
      http.put(`/api/events/${soldOut.id}`, async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>
        return HttpResponse.json({ ...soldOut, name: 'Jazz on the Roof' })
      }),
    )
    renderApp(`/admin/events/${soldOut.id}/edit`)
    const user = userEvent.setup()

    const name = await screen.findByLabelText('Name')
    expect(name).toHaveValue('Jazz on the Terrace')
    await user.clear(name)
    await user.type(name, 'Jazz on the Roof')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Saved Jazz on the Roof')
    expect(body).not.toHaveProperty('seats_available')
    expect(body).toMatchObject({ code: 'JAZZ-2027', name: 'Jazz on the Roof' })
  })

  it("shows the server's reason when an event can no longer be edited", async () => {
    const event = makeEvent({ starts_at: new Date(Date.now() + 86400_000).toISOString() })
    adminData()
    server.use(
      http.get(`/api/events/${event.id}`, () => HttpResponse.json(event)),
      http.put(`/api/events/${event.id}`, () => problem(409, 'EVENT_ALREADY_STARTED', 'This event has already started.')),
    )
    renderApp(`/admin/events/${event.id}/edit`)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Save changes' }))

    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('This event has already started.'))
  })
})

/**
 * The server keeps every event on its own side of the DEMO- line (ADR-024): a demo event keeps
 * a DEMO- code, and an ordinary event can never take one. The edit form must apply the same
 * rule for the event being edited, or no seeded demo event could be edited at all.
 */
describe('editing event codes and the DEMO- namespace', () => {
  const future = new Date(Date.now() + 9 * 86400_000).toISOString()

  function editing(event: ReturnType<typeof makeEvent>) {
    adminData()
    const sent: Record<string, unknown>[] = []
    server.use(
      http.get(`/api/events/${event.id}`, () => HttpResponse.json(event)),
      http.put(`/api/events/${event.id}`, async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>
        sent.push(body)
        return HttpResponse.json({ ...event, ...body })
      }),
    )
    renderApp(`/admin/events/${event.id}/edit`)
    return { sent, user: userEvent.setup() }
  }

  async function replace(user: ReturnType<typeof userEvent.setup>, label: string, value: string) {
    const field = await screen.findByLabelText(label)
    await user.clear(field)
    await user.type(field, value)
  }

  it('edits a demo event that keeps its DEMO- code', async () => {
    const demo = makeEvent({ code: 'DEMO-JAZZ-TERRACE', starts_at: future })
    const { sent, user } = editing(demo)

    await replace(user, 'Name', 'Jazz on the Roof')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Saved Jazz on the Roof (DEMO-JAZZ-TERRACE)')
    expect(sent).toHaveLength(1)
    expect(sent[0]).toMatchObject({ code: 'DEMO-JAZZ-TERRACE', name: 'Jazz on the Roof' })
  })

  it('moves a demo event to another DEMO- code', async () => {
    const demo = makeEvent({ code: 'DEMO-JAZZ-TERRACE', starts_at: future })
    const { sent, user } = editing(demo)

    await replace(user, 'Event code', 'DEMO-JAZZ-ROOF')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(await screen.findByRole('status')).toHaveTextContent('(DEMO-JAZZ-ROOF)')
    expect(sent[0]).toMatchObject({ code: 'DEMO-JAZZ-ROOF' })
  })

  it('stops a demo event from leaving DEMO- before anything is sent', async () => {
    const demo = makeEvent({ code: 'DEMO-JAZZ-TERRACE', starts_at: future })
    const { sent, user } = editing(demo)

    await replace(user, 'Event code', 'JAZZ-ROOF')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(await screen.findByText('This is a demo event, so its code must start with DEMO-.')).toBeInTheDocument()
    expect(screen.getByLabelText('Event code')).toHaveAttribute('aria-invalid', 'true')
    expect(sent).toHaveLength(0)
  })

  it('stops an ordinary event from taking a DEMO- code before anything is sent', async () => {
    const ordinary = makeEvent({ code: 'JAZZ-2027', starts_at: future })
    const { sent, user } = editing(ordinary)

    await replace(user, 'Event code', 'DEMO-JAZZ')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(await screen.findByText('Codes starting with DEMO- are reserved for demo events.')).toBeInTheDocument()
    expect(sent).toHaveLength(0)
  })

  it('refuses a DEMO- code for a new event before anything is sent', async () => {
    adminData()
    let posted = false
    server.use(http.post('/api/events', () => ((posted = true), HttpResponse.json({}, { status: 201 }))))
    renderApp('/admin/events/new')
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Event code'), 'DEMO-PARTY')
    await user.click(screen.getByRole('button', { name: 'Create event' }))

    expect(await screen.findByText('Codes starting with DEMO- are reserved for demo events.')).toBeInTheDocument()
    expect(posted).toBe(false)
  })
})

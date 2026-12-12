import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import type { Event } from '../api/types'
import { cookieNames, customer, makeBooking, makeEvent, problem, signedInAs } from '../test/fixtures'
import { renderApp } from '../test/render'
import { server } from '../test/server'

const EVENT = makeEvent({ seats_available: 5, total_seats: 40 })
const PATH = `/events/${EVENT.id}`

function eventIs(event: Event | (() => Event)) {
  server.use(
    http.get(`/api/events/${EVENT.id}`, () => HttpResponse.json(typeof event === 'function' ? event() : event)),
  )
}

/** Record every booking request; answer with `respond` (a booking by default). */
function bookings(respond: (n: number) => Response = () => HttpResponse.json(makeBooking(), { status: 201 })) {
  const sent: { tickets: number; key: string | null }[] = []
  server.use(
    cookieNames,
    http.post(`/api/events/${EVENT.id}/book`, async ({ request }) => {
      const body = (await request.json()) as { tickets: number }
      sent.push({ tickets: body.tickets, key: request.headers.get('idempotency-key') })
      return respond(sent.length)
    }),
  )
  return sent
}

describe('event detail', () => {
  it('shows the event: name, time, venue, price, seats and description', async () => {
    server.use(signedInAs(customer))
    eventIs(EVENT)

    renderApp(PATH)

    expect(await screen.findByRole('heading', { name: 'Jazz on the Terrace' })).toBeInTheDocument()
    expect(screen.getByText('The Foundry, Mumbai')).toBeInTheDocument()
    expect(screen.getByText('₹499.00 per ticket')).toBeInTheDocument()
    expect(screen.getByText('Only 5 seats left')).toBeInTheDocument()
    expect(screen.getByText('An evening of jazz.')).toBeInTheDocument()
  })

  it('explains when the event no longer exists', async () => {
    server.use(
      signedInAs(customer),
      http.get(`/api/events/${EVENT.id}`, () => problem(404, 'EVENT_NOT_FOUND', 'Event not found.')),
    )

    renderApp(PATH)

    expect(await screen.findByRole('heading', { name: "This event isn't available" })).toBeInTheDocument()
  })
})

describe('booking tickets', () => {
  it('starts at one ticket and shows the exact total as the count changes', async () => {
    server.use(signedInAs(customer))
    eventIs(EVENT)
    renderApp(PATH)
    const user = userEvent.setup()

    expect(await screen.findByLabelText('Tickets')).toHaveValue(1)
    expect(screen.getByTestId('total')).toHaveTextContent('₹499.00')
    await user.click(screen.getByRole('button', { name: 'One more ticket' }))

    expect(screen.getByLabelText('Tickets')).toHaveValue(2)
    expect(screen.getByTestId('total')).toHaveTextContent('₹998.00')
  })

  it('keeps the count between one and the seats available', async () => {
    server.use(signedInAs(customer))
    eventIs(EVENT) // 5 seats
    renderApp(PATH)
    const user = userEvent.setup()
    const fewer = await screen.findByRole('button', { name: 'One fewer ticket' })
    const more = screen.getByRole('button', { name: 'One more ticket' })

    expect(fewer).toBeDisabled()
    for (let i = 0; i < 6; i += 1) await user.click(more)

    expect(screen.getByLabelText('Tickets')).toHaveValue(5)
    expect(more).toBeDisabled()
  })

  it('books the chosen number of tickets with an idempotency key, then confirms', async () => {
    server.use(signedInAs(customer))
    eventIs(EVENT)
    const sent = bookings()
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'One more ticket' }))
    await user.click(screen.getByRole('button', { name: 'Book 2 tickets' }))

    expect(await screen.findByRole('status')).toHaveTextContent("You're booked")
    expect(screen.getByRole('status')).toHaveTextContent('2 tickets')
    expect(screen.getByRole('status')).toHaveTextContent('₹998.00')
    expect(screen.getByRole('link', { name: 'See my bookings' })).toHaveAttribute('href', '/bookings')
    expect(sent).toHaveLength(1)
    expect(sent[0]!.tickets).toBe(2)
    expect(sent[0]!.key).toMatch(/^[A-Za-z0-9._:-]{1,64}$/)
  })

  it('retries with the same key after a network failure, so the booking cannot happen twice', async () => {
    server.use(signedInAs(customer))
    eventIs(EVENT)
    const sent = bookings((n) => (n === 1 ? HttpResponse.error() : HttpResponse.json(makeBooking({ tickets: 1 }), { status: 201 })))
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Book 1 ticket' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/connect/i)
    await user.click(screen.getByRole('button', { name: 'Book 1 ticket' }))

    await screen.findByText(/You're booked/)
    expect(sent).toHaveLength(2)
    expect(sent[1]!.key).toBe(sent[0]!.key)
  })

  it('uses a new key when the ticket count changes', async () => {
    server.use(signedInAs(customer))
    eventIs(EVENT)
    const sent = bookings(() => problem(409, 'INSUFFICIENT_SEATS', 'Only 1 seat is available for this event.'))
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Book 1 ticket' }))
    await screen.findByRole('alert')
    await user.click(screen.getByRole('button', { name: 'One more ticket' }))
    await user.click(screen.getByRole('button', { name: 'Book 2 tickets' }))

    await waitFor(() => expect(sent).toHaveLength(2))
    expect(sent[1]!.key).not.toBe(sent[0]!.key)
  })

  it("shows the server's reason and refreshes the seats when too few remain", async () => {
    let seats = 5
    server.use(signedInAs(customer))
    eventIs(() => makeEvent({ seats_available: seats, total_seats: 40 }))
    bookings(() => {
      seats = 1
      return problem(409, 'INSUFFICIENT_SEATS', 'Only 1 seats are available for this event.')
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'One more ticket' }))
    await user.click(screen.getByRole('button', { name: 'Book 2 tickets' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Only 1 seats are available for this event.')
    expect(await screen.findByText('Only 1 seat left')).toBeInTheDocument()
    expect(screen.getByLabelText('Tickets')).toHaveValue(1)
  })

  it('disables booking with the reason when the event is sold out', async () => {
    server.use(signedInAs(customer))
    eventIs(makeEvent({ seats_available: 0, is_bookable: false }))

    renderApp(PATH)

    expect(await screen.findByRole('button', { name: /Book/ })).toBeDisabled()
    expect(screen.getByText('This event is sold out.')).toBeInTheDocument()
  })

  it('disables booking with the reason once the event has started', async () => {
    server.use(signedInAs(customer))
    eventIs(makeEvent({ starts_at: '2020-01-01T10:00:00Z', is_bookable: false }))

    renderApp(PATH)

    expect(await screen.findByRole('button', { name: /Book/ })).toBeDisabled()
    expect(screen.getByText('This event has already started, so it can no longer be booked.')).toBeInTheDocument()
  })
})

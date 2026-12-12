import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import type { Booking } from '../api/types'
import { cookieNames, customer, makeBooking, page, problem, signedInAs } from '../test/fixtures'
import { renderApp } from '../test/render'
import { server } from '../test/server'

const CANCELLABLE = makeBooking()
const STARTED = makeBooking({
  id: 'b-started',
  can_cancel: false,
  event: { ...makeBooking().event, id: 'e-started', name: 'Winter Jazz', starts_at: '2026-11-01T14:00:00Z' },
})

/** GET /api/bookings/me, recording the views asked for. */
function myBookings(byView: Partial<Record<string, Booking[]>>) {
  const views: string[] = []
  server.use(
    http.get('/api/bookings/me', ({ request }) => {
      const view = new URL(request.url).searchParams.get('view') ?? ''
      views.push(view)
      return HttpResponse.json(page(byView[view] ?? []))
    }),
  )
  return views
}

function row(name: string) {
  return screen.getByRole('link', { name }).closest('li')!
}

describe('My bookings', () => {
  it('shows upcoming bookings first, with tickets, total and status', async () => {
    server.use(signedInAs(customer))
    const views = myBookings({ upcoming: [CANCELLABLE] })

    renderApp('/bookings')

    await screen.findByRole('link', { name: 'Jazz on the Terrace' })
    const jazz = row('Jazz on the Terrace')
    expect(within(jazz).getByText('2 tickets')).toBeInTheDocument()
    expect(within(jazz).getByText('₹998.00')).toBeInTheDocument()
    expect(within(jazz).getByText('Confirmed')).toBeInTheDocument()
    expect(views).toEqual(['upcoming'])
    expect(screen.getByRole('tab', { name: 'Upcoming' })).toHaveAttribute('aria-selected', 'true')
  })

  it('switches between upcoming, past and cancelled, keeping the tab in the URL', async () => {
    server.use(signedInAs(customer))
    const views = myBookings({ upcoming: [CANCELLABLE], past: [STARTED] })
    const app = renderApp('/bookings')
    const user = userEvent.setup()
    await screen.findByRole('link', { name: 'Jazz on the Terrace' })

    await user.click(screen.getByRole('tab', { name: 'Past' }))

    expect(await screen.findByRole('link', { name: 'Winter Jazz' })).toBeInTheDocument()
    expect(app.location().search).toBe('?view=past')
    await user.click(screen.getByRole('tab', { name: 'Cancelled' }))
    expect(await screen.findByText("You haven't cancelled any bookings.")).toBeInTheDocument()
    expect(views).toEqual(['upcoming', 'past', 'cancelled'])
  })

  it('offers Cancel only on bookings that can still be cancelled', async () => {
    server.use(signedInAs(customer))
    myBookings({ upcoming: [CANCELLABLE, STARTED] })

    renderApp('/bookings')

    await screen.findByRole('link', { name: 'Jazz on the Terrace' })
    expect(within(row('Jazz on the Terrace')).getByRole('button', { name: 'Cancel booking' })).toBeInTheDocument()
    expect(within(row('Winter Jazz')).queryByRole('button', { name: 'Cancel booking' })).not.toBeInTheDocument()
  })

  it('asks for confirmation, cancels through the API and says the seats went back', async () => {
    let cancelledId = ''
    let cancelled = false
    server.use(
      signedInAs(customer),
      cookieNames,
      http.post('/api/bookings/:id/cancel', ({ params }) => {
        cancelledId = String(params.id)
        cancelled = true
        return HttpResponse.json(makeBooking({ status: 'cancelled', can_cancel: false, cancelled_at: '2026-12-12T05:00:00Z' }))
      }),
      http.get('/api/bookings/me', () => HttpResponse.json(page(cancelled ? [] : [CANCELLABLE]))),
    )
    renderApp('/bookings')
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Cancel booking' }))
    expect(screen.getByText("Cancel these 2 tickets? This can't be undone.")).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Yes, cancel' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Booking cancelled. 2 seats have been returned to Jazz on the Terrace.')
    expect(cancelledId).toBe(CANCELLABLE.id)
    expect(await screen.findByText("You don't have any upcoming bookings.")).toBeInTheDocument()
  })

  it('does nothing if the user decides to keep the tickets', async () => {
    let requests = 0
    server.use(
      signedInAs(customer),
      http.post('/api/bookings/:id/cancel', () => {
        requests += 1
        return HttpResponse.json({})
      }),
    )
    myBookings({ upcoming: [CANCELLABLE] })
    renderApp('/bookings')
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Cancel booking' }))
    await user.click(screen.getByRole('button', { name: 'Keep them' }))

    expect(screen.getByRole('button', { name: 'Cancel booking' })).toBeInTheDocument()
    expect(requests).toBe(0)
  })

  it("shows the server's reason when a booking can no longer be cancelled", async () => {
    server.use(
      signedInAs(customer),
      cookieNames,
      http.post('/api/bookings/:id/cancel', () =>
        problem(409, 'EVENT_ALREADY_STARTED', 'This event has already started.'),
      ),
    )
    myBookings({ upcoming: [CANCELLABLE] })
    renderApp('/bookings')
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Cancel booking' }))
    await user.click(screen.getByRole('button', { name: 'Yes, cancel' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('This event has already started.')
  })

  it('points a user with no upcoming bookings to the events', async () => {
    server.use(signedInAs(customer))
    myBookings({})

    renderApp('/bookings')

    expect(await screen.findByText("You don't have any upcoming bookings.")).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Find an event' })).toHaveAttribute('href', '/events')
  })

  it('shows a cancelled booking with when it was cancelled', async () => {
    server.use(signedInAs(customer))
    myBookings({ cancelled: [makeBooking({ status: 'cancelled', can_cancel: false, cancelled_at: '2026-12-12T05:00:00Z' })] })

    renderApp('/bookings?view=cancelled')

    await screen.findByRole('link', { name: 'Jazz on the Terrace' })
    expect(within(row('Jazz on the Terrace')).getByText('Cancelled')).toBeInTheDocument()
    expect(within(row('Jazz on the Terrace')).getByText(/cancelled /)).toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole('tab', { name: 'Cancelled' })).toHaveAttribute('aria-selected', 'true'))
  })
})

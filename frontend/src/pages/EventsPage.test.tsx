import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { customer, listedEvents, makeEvent, page, problem, signedInAs } from '../test/fixtures'
import { renderApp } from '../test/render'
import { server } from '../test/server'

function recordSearches(items = [makeEvent()]) {
  const urls: URL[] = []
  server.use(
    http.get('/api/events/search', ({ request }) => {
      urls.push(new URL(request.url))
      return HttpResponse.json(page(items))
    }),
  )
  return urls
}

describe('event discovery', () => {
  it('lists upcoming events with their date, venue, price and seats', async () => {
    server.use(
      signedInAs(customer),
      listedEvents([
        makeEvent(),
        makeEvent({ id: 'e2', code: 'LAST-LAUGH', name: 'The Last Laugh', category: 'comedy', seats_available: 0, is_bookable: false }),
      ]),
    )

    renderApp('/events')

    const jazz = (await screen.findByRole('heading', { name: 'Jazz on the Terrace' })).closest('article')!
    expect(within(jazz).getByText('The Foundry, Mumbai')).toBeInTheDocument()
    expect(within(jazz).getByText('₹499.00')).toBeInTheDocument()
    expect(within(jazz).getByText('120 seats left')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Jazz on the Terrace/ })).toHaveAttribute('href', `/events/${makeEvent().id}`)
    expect(screen.getByText('Sold out')).toBeInTheDocument()
    expect(screen.getByText('2 events')).toBeInTheDocument()
  })

  it('uses the plain list when nothing is filtered, and search once a filter is set', async () => {
    let listed = 0
    server.use(
      signedInAs(customer),
      http.get('/api/events', () => {
        listed += 1
        return HttpResponse.json(page([makeEvent()]))
      }),
    )
    const searches = recordSearches()
    const app = renderApp('/events')
    const user = userEvent.setup()
    await screen.findByRole('heading', { name: 'Jazz on the Terrace' })

    await user.type(screen.getByLabelText('Event name'), 'jazz')
    await user.selectOptions(screen.getByLabelText('Category'), 'concert')
    await user.click(screen.getByText('More filters: venue, dates and price'))
    await user.type(screen.getByLabelText('Lowest price (₹)'), '100')
    await user.selectOptions(screen.getByLabelText('Sort by'), 'ticket_price')
    await user.click(screen.getByRole('button', { name: 'Search events' }))

    await waitFor(() => expect(searches).toHaveLength(1))
    expect(listed).toBe(1)
    const sent = searches[0]!.searchParams
    expect(Object.fromEntries(sent)).toEqual({
      name: 'jazz',
      category: 'concert',
      min_price: '100',
      sort: 'ticket_price',
      page: '1',
      page_size: '12',
    })
    expect(new URLSearchParams(app.location().search).get('category')).toBe('concert')
  })

  it('sends a date range as whole local days, with an offset', async () => {
    server.use(signedInAs(customer))
    const searches = recordSearches()

    renderApp('/events?from=2027-01-01&to=2027-01-31')

    await waitFor(() => expect(searches).toHaveLength(1))
    expect(searches[0]!.searchParams.get('date_from')).toBe(new Date('2027-01-01T00:00:00').toISOString())
    expect(searches[0]!.searchParams.get('date_to')).toBe(new Date('2027-01-31T23:59:59.999').toISOString())
  })

  it('restores the filters from the URL, so a filtered view can be shared', async () => {
    server.use(signedInAs(customer))
    recordSearches()

    renderApp('/events?venue=Mumbai&category=theatre')

    expect(await screen.findByLabelText('Venue')).toHaveValue('Mumbai')
    expect(screen.getByLabelText('Category')).toHaveValue('theatre')
    // An active "more" filter keeps its section open, so it is never hidden.
    expect(screen.getByText('More filters: venue, dates and price').closest('details')).toHaveAttribute('open')
  })

  it('catches an impossible price range before asking the server', async () => {
    server.use(signedInAs(customer), listedEvents([makeEvent()]))
    const searches = recordSearches()
    renderApp('/events')
    const user = userEvent.setup()
    await screen.findByRole('heading', { name: 'Jazz on the Terrace' })

    await user.click(screen.getByText('More filters: venue, dates and price'))
    await user.type(screen.getByLabelText('Lowest price (₹)'), '900')
    await user.type(screen.getByLabelText('Highest price (₹)'), '100')
    await user.click(screen.getByRole('button', { name: 'Search events' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('lowest price must not be more than the highest')
    expect(searches).toHaveLength(0)
  })

  it('says when nothing matches and offers to clear the filters', async () => {
    server.use(signedInAs(customer), listedEvents([makeEvent()]))
    recordSearches([])
    const app = renderApp('/events?category=sports')
    const user = userEvent.setup()

    expect(await screen.findByRole('heading', { name: 'No events match these filters' })).toBeInTheDocument()
    await user.click(screen.getAllByRole('button', { name: 'Clear filters' }).at(-1)!)

    await waitFor(() => expect(app.location().search).toBe(''))
    expect(await screen.findByRole('heading', { name: 'Jazz on the Terrace' })).toBeInTheDocument()
  })

  it('says so when there are no upcoming events at all', async () => {
    server.use(signedInAs(customer), listedEvents([]))

    renderApp('/events')

    expect(await screen.findByRole('heading', { name: 'No upcoming events yet' })).toBeInTheDocument()
  })

  it('shows a server error with its reference and lets the user retry', async () => {
    let calls = 0
    server.use(
      signedInAs(customer),
      http.get('/api/events', () => {
        calls += 1
        return calls === 1 ? problem(500, 'INTERNAL_ERROR', 'Something went wrong on our side.') : HttpResponse.json(page([makeEvent()]))
      }),
    )
    renderApp('/events')
    const user = userEvent.setup()

    expect(await screen.findByRole('alert')).toHaveTextContent('Reference req-test')
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByRole('heading', { name: 'Jazz on the Terrace' })).toBeInTheDocument()
  })

  it('pages through long results', async () => {
    const seen: string[] = []
    server.use(
      signedInAs(customer),
      http.get('/api/events', ({ request }) => {
        const pageNo = new URL(request.url).searchParams.get('page') ?? '1'
        seen.push(pageNo)
        return HttpResponse.json(page([makeEvent({ name: `Event on page ${pageNo}` })], { page: Number(pageNo), page_size: 12, total: 30 }))
      }),
    )
    const app = renderApp('/events')
    const user = userEvent.setup()

    expect(await screen.findByText('Page 1 of 3')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Next' }))

    expect(await screen.findByRole('heading', { name: 'Event on page 2' })).toBeInTheDocument()
    expect(app.location().search).toBe('?page=2')
    expect(seen).toEqual(['1', '2'])
  })
})

import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router'
import { events } from '../api/endpoints'
import { keys } from '../api/queryKeys'
import { Button } from '../components/Button'
import { ErrorNotice } from '../components/ErrorNotice'
import { Pagination } from '../components/Pagination'
import { Spinner } from '../components/Spinner'
import { EventCard } from '../features/events/EventCard'
import { SearchFilters } from '../features/events/SearchFilters'
import { EMPTY_FILTERS, filtersFromParams, filtersToParams, hasFilters, toSearch, type Filters } from '../features/events/filters'

const PAGE_SIZE = 12

export function EventsPage() {
  const [params, setParams] = useSearchParams()
  const filters = filtersFromParams(params)
  const page = Math.max(1, Number(params.get('page')) || 1)
  const filtered = hasFilters(filters)

  const query = useQuery({
    queryKey: [...keys.events, filtered ? toSearch(filters, page, PAGE_SIZE) : { page }],
    // No filters: the plain list of upcoming events. Any filter: the search endpoint.
    queryFn: () =>
      filtered ? events.search(toSearch(filters, page, PAGE_SIZE)) : events.list({ page, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
  })

  const apply = (next: Filters, nextPage = 1) => setParams(filtersToParams(next, nextPage))

  return (
    <div>
      <h1 className="text-4xl font-medium">Upcoming events</h1>
      <p className="mt-2 text-stone">Pick an event to see the details and book seats.</p>

      <div className="mt-6">
        {/* key: reset the form's draft when the URL changes (back button, clear). */}
        <SearchFilters key={params.toString()} initial={filters} onApply={(next) => apply(next)} />
      </div>

      <section aria-live="polite" aria-busy={query.isFetching} className="mt-10">
        {query.isPending ? (
          <Spinner label="Finding events" />
        ) : query.isError ? (
          <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />
        ) : query.data.items.length === 0 ? (
          <div className="max-w-lg py-10">
            <h2 className="text-2xl font-medium">{filtered ? 'No events match these filters' : 'No upcoming events yet'}</h2>
            <p className="mt-2 text-stone">
              {filtered ? 'Try a wider date range or a different category.' : 'New events will appear here as soon as they are announced.'}
            </p>
            {filtered && (
              <Button className="mt-5" variant="secondary" onClick={() => apply(EMPTY_FILTERS)}>
                Clear filters
              </Button>
            )}
          </div>
        ) : (
          <>
            <p className="mb-6 text-sm text-stone">
              {query.data.total} {query.data.total === 1 ? 'event' : 'events'}
            </p>
            <ul className="grid grid-cols-2 gap-x-4 gap-y-8 sm:grid-cols-3 sm:gap-x-6 lg:grid-cols-4">
              {query.data.items.map((event) => (
                <li key={event.id}>
                  <EventCard event={event} />
                </li>
              ))}
            </ul>
            <Pagination page={page} pageSize={PAGE_SIZE} total={query.data.total} onPage={(p) => apply(filters, p)} />
          </>
        )}
      </section>
    </div>
  )
}

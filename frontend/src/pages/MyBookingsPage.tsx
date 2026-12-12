import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { bookings } from '../api/endpoints'
import { keys } from '../api/queryKeys'
import type { Booking, BookingView } from '../api/types'
import { buttonClass } from '../components/buttonClass'
import { ErrorNotice } from '../components/ErrorNotice'
import { Pagination } from '../components/Pagination'
import { Spinner } from '../components/Spinner'
import { BookingRow } from '../features/bookings/BookingRow'

interface Tab {
  view: BookingView
  label: string
  empty: string
}

const UPCOMING: Tab = { view: 'upcoming', label: 'Upcoming', empty: "You don't have any upcoming bookings." }
const TABS: Tab[] = [
  UPCOMING,
  { view: 'past', label: 'Past', empty: 'Events you have attended will appear here.' },
  { view: 'cancelled', label: 'Cancelled', empty: "You haven't cancelled any bookings." },
]
const PAGE_SIZE = 10

export function MyBookingsPage() {
  const [params, setParams] = useSearchParams()
  const tab = TABS.find((t) => t.view === params.get('view')) ?? UPCOMING
  const view = tab.view
  const page = Math.max(1, Number(params.get('page')) || 1)
  const [notice, setNotice] = useState<string | null>(null)

  const query = useQuery({
    queryKey: [...keys.bookings, view, page],
    queryFn: () => bookings.mine({ view, page, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
  })

  const show = (next: BookingView, nextPage = 1) => {
    setNotice(null)
    setParams(nextPage > 1 ? { view: next, page: String(nextPage) } : next === 'upcoming' ? {} : { view: next })
  }
  const cancelled = (b: Booking) =>
    setNotice(`Booking cancelled. ${b.tickets} ${b.tickets === 1 ? 'seat has' : 'seats have'} been returned to ${b.event.name}.`)

  return (
    <div>
      <h1 className="text-4xl font-medium">My bookings</h1>

      <div role="tablist" aria-label="Bookings" className="mt-6 flex gap-6 border-b border-line">
        {TABS.map((t) => (
          <button
            key={t.view}
            type="button"
            role="tab"
            aria-selected={t.view === view}
            onClick={() => show(t.view)}
            className={`-mb-px border-b-2 pb-2 font-display text-sm ${t.view === view ? 'border-ink font-medium' : 'border-transparent text-stone hover:text-ink'}`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {notice && (
        <p role="status" className="mt-6 border-l-4 border-lime bg-ink p-4 text-ivory">
          {notice}
        </p>
      )}

      <section role="tabpanel" aria-label={tab.label} aria-busy={query.isFetching} className="mt-6">
        {query.isPending ? (
          <Spinner label="Loading your bookings" />
        ) : query.isError ? (
          <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />
        ) : query.data.items.length === 0 ? (
          <div className="py-10">
            <p className="text-lg">{tab.empty}</p>
            {view === 'upcoming' && (
              <Link to="/events" className={`${buttonClass('primary')} mt-5`}>
                Find an event
              </Link>
            )}
          </div>
        ) : (
          <>
            <ul className="border-b border-ink">
              {query.data.items.map((booking) => (
                <BookingRow key={booking.id} booking={booking} onCancelled={cancelled} />
              ))}
            </ul>
            <Pagination page={page} pageSize={PAGE_SIZE} total={query.data.total} onPage={(p) => show(view, p)} />
          </>
        )}
      </section>
    </div>
  )
}

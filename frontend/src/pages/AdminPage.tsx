import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router'
import { admin } from '../api/endpoints'
import { keys } from '../api/queryKeys'
import { buttonClass } from '../components/buttonClass'
import { ErrorNotice } from '../components/ErrorNotice'
import { Pagination } from '../components/Pagination'
import { Spinner } from '../components/Spinner'
import { AdminEventRow } from '../features/admin/AdminEventRow'
import { formatMoney } from '../lib/format'

const PAGE_SIZE = 20

export function AdminPage() {
  const location = useLocation()
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Number(params.get('page')) || 1)
  // A message handed over by the event form after saving.
  const [notice, setNotice] = useState<string | null>((location.state as { notice?: string } | null)?.notice ?? null)

  const summary = useQuery({ queryKey: [...keys.admin, 'summary'], queryFn: admin.summary })
  const list = useQuery({
    queryKey: [...keys.admin, 'events', page],
    queryFn: () => admin.events({ page, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
  })

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-4xl font-medium">Admin</h1>
          <p className="mt-2 text-stone">Create and edit events, add seats, and follow sales.</p>
        </div>
        <Link to="/admin/events/new" className={buttonClass('primary')}>
          New event
        </Link>
      </div>

      {notice && (
        <p role="status" className="mt-6 border-l-4 border-lime bg-ink p-4 text-ivory">
          {notice}
        </p>
      )}

      <section aria-labelledby="summary-title" className="mt-8">
        <h2 id="summary-title" className="sr-only">
          Summary
        </h2>
        {summary.isPending ? (
          <Spinner label="Loading the summary" />
        ) : summary.isError ? (
          <ErrorNotice error={summary.error} onRetry={() => void summary.refetch()} />
        ) : (
          <dl className="grid grid-cols-2 border-y border-ink sm:grid-cols-4">
            {[
              ['Revenue', formatMoney(summary.data.revenue)],
              ['Tickets sold', String(summary.data.tickets_sold)],
              ['Upcoming events', String(summary.data.upcoming_events)],
              ['Seats still free', `${summary.data.upcoming_seats_available} of ${summary.data.upcoming_capacity}`],
            ].map(([label, value]) => (
              <div key={label} className="border-line px-1 py-4 sm:border-l sm:px-4 sm:first:border-l-0 sm:first:pl-0">
                <dt className="text-sm text-stone">{label}</dt>
                <dd className="mt-1 font-mono text-2xl">{value}</dd>
              </div>
            ))}
          </dl>
        )}
        {summary.data && (
          <p className="mt-2 text-sm text-stone">
            {summary.data.confirmed_bookings} confirmed and {summary.data.cancelled_bookings} cancelled bookings.
          </p>
        )}
      </section>

      <section aria-labelledby="events-title" className="mt-10">
        <h2 id="events-title" className="text-2xl font-medium">
          All events
        </h2>
        <p className="mt-1 text-sm text-stone">Including past and deleted events.</p>
        {list.isPending ? (
          <Spinner label="Loading events" />
        ) : list.isError ? (
          <ErrorNotice error={list.error} onRetry={() => void list.refetch()} />
        ) : list.data.items.length === 0 ? (
          <p className="py-8">No events yet. Create the first one.</p>
        ) : (
          <>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[760px] text-left">
                <thead>
                  <tr className="font-display text-sm text-stone">
                    <th scope="col" className="py-2 pr-4 font-medium">Event</th>
                    <th scope="col" className="py-2 pr-4 font-medium">Starts</th>
                    <th scope="col" className="py-2 pr-4 text-right font-medium">Price</th>
                    <th scope="col" className="py-2 pr-4 text-right font-medium">Sold</th>
                    <th scope="col" className="py-2 pr-4 text-right font-medium">Revenue</th>
                    <th scope="col" className="py-2 font-medium">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {list.data.items.map((event) => (
                    <AdminEventRow key={event.id} event={event} onDone={setNotice} />
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={page} pageSize={PAGE_SIZE} total={list.data.total} onPage={(p) => setParams(p > 1 ? { page: String(p) } : {})} />
          </>
        )}
      </section>
    </div>
  )
}

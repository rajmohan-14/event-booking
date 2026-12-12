import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { ApiError } from '../api/client'
import { events } from '../api/endpoints'
import { keys } from '../api/queryKeys'
import { buttonClass } from '../components/buttonClass'
import { ErrorNotice } from '../components/ErrorNotice'
import { PageMessage } from '../components/PageMessage'
import { Poster } from '../components/Poster'
import { Spinner } from '../components/Spinner'
import { BookingPanel } from '../features/booking/BookingPanel'
import { AvailabilityTag } from '../features/events/AvailabilityTag'
import { availability, formatDateTime, formatPrice } from '../lib/format'

export function EventDetailPage() {
  const { id = '' } = useParams()
  const query = useQuery({ queryKey: keys.event(id), queryFn: () => events.get(id) })

  if (query.isPending) return <Spinner label="Loading the event" />
  if (query.isError) {
    const gone = query.error instanceof ApiError && [404, 422].includes(query.error.status)
    return gone ? (
      <PageMessage
        title="This event isn't available"
        action={
          <Link to="/events" className={buttonClass('primary')}>
            See upcoming events
          </Link>
        }
      >
        It may have been removed, or the link is wrong.
      </PageMessage>
    ) : (
      <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />
    )
  }

  const event = query.data
  return (
    <article>
      <Link to="/events" className="text-sm text-stone underline underline-offset-4">
        All events
      </Link>
      <div className="mt-6 grid gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)_minmax(280px,0.9fr)]">
        <div className="w-full max-w-[260px] border border-ink sm:max-w-sm lg:max-w-none">
          <Poster code={event.code} category={event.category} className="aspect-[4/5] w-full" />
        </div>
        <div>
          <p className="font-display text-sm capitalize text-stone">{event.category}</p>
          <h1 className="mt-1 font-serif text-5xl leading-[1.02] font-normal tracking-normal">{event.name}</h1>
          <dl className="mt-6 grid grid-cols-[auto_1fr] gap-x-6 gap-y-3">
            <dt className="text-stone">When</dt>
            <dd>{formatDateTime(event.starts_at)}</dd>
            <dt className="text-stone">Where</dt>
            <dd>{event.venue}</dd>
            <dt className="text-stone">Price</dt>
            <dd className="font-mono">{formatPrice(event.ticket_price)} per ticket</dd>
            <dt className="text-stone">Seats</dt>
            <dd>
              <AvailabilityTag availability={availability(event)} />
            </dd>
            <dt className="text-stone">Code</dt>
            <dd className="font-mono">{event.code}</dd>
          </dl>
          {event.description && <p className="mt-6 max-w-prose leading-relaxed">{event.description}</p>}
        </div>
        <BookingPanel event={event} />
      </div>
    </article>
  )
}

import { Link } from 'react-router'
import type { Event } from '../../api/types'
import { Poster } from '../../components/Poster'
import { availability, formatDateTime, formatPrice } from '../../lib/format'
import { AvailabilityTag } from './AvailabilityTag'

export function EventCard({ event }: { event: Event }) {
  return (
    <article className="group">
      <Link to={`/events/${event.id}`} className="block">
        <div className="overflow-hidden border border-ink">
          <Poster code={event.code} category={event.category} className="aspect-[3/4] transition-transform duration-300 group-hover:scale-[1.02]" />
        </div>
        <h2 className="mt-3 font-serif text-2xl leading-tight font-normal tracking-normal group-hover:underline group-hover:underline-offset-4">
          {event.name}
        </h2>
      </Link>
      <p className="mt-1 text-sm text-stone">{formatDateTime(event.starts_at)}</p>
      <p className="text-sm text-stone">{event.venue}</p>
      <div className="mt-2 flex items-center justify-between gap-3">
        <span className="font-mono text-sm">{formatPrice(event.ticket_price)}</span>
        <AvailabilityTag availability={availability(event)} />
      </div>
    </article>
  )
}

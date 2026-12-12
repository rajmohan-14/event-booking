import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { bookings } from '../../api/endpoints'
import { keys } from '../../api/queryKeys'
import type { Booking } from '../../api/types'
import { Button } from '../../components/Button'
import { ErrorNotice } from '../../components/ErrorNotice'
import { Poster } from '../../components/Poster'
import { formatDateTime, formatPrice } from '../../lib/format'

function tickets(n: number): string {
  return `${n} ${n === 1 ? 'ticket' : 'tickets'}`
}

/** One booking as a ticket stub, with cancellation for bookings that still allow it. */
export function BookingRow({ booking, onCancelled }: { booking: Booking; onCancelled: (b: Booking) => void }) {
  const queryClient = useQueryClient()
  const [confirming, setConfirming] = useState(false)
  const cancel = useMutation({
    mutationFn: () => bookings.cancel(booking.id),
    onSuccess: (cancelled) => {
      setConfirming(false)
      onCancelled(cancelled)
      void queryClient.invalidateQueries({ queryKey: keys.bookings })
      void queryClient.invalidateQueries({ queryKey: keys.event(booking.event.id) })
      void queryClient.invalidateQueries({ queryKey: keys.events })
    },
  })
  const cancelled = booking.status === 'cancelled'

  return (
    <li className="grid grid-cols-[72px_1fr] gap-4 border-t border-ink py-5 sm:grid-cols-[96px_1fr_auto]">
      <div className="self-start border border-ink">
        <Poster code={booking.event.code} category={booking.event.category} className="aspect-[4/5] w-full" />
      </div>
      <div className="min-w-0">
        <h2 className="font-serif text-2xl leading-tight font-normal tracking-normal">
          <Link to={`/events/${booking.event.id}`} className="hover:underline hover:underline-offset-4">
            {booking.event.name}
          </Link>
        </h2>
        <p className="mt-1 text-sm text-stone">{formatDateTime(booking.event.starts_at)}</p>
        <p className="text-sm text-stone">{booking.event.venue}</p>
        <p className="mt-2">
          <span>{tickets(booking.tickets)}</span>
          <span className="ml-3 font-mono">{formatPrice(booking.total_price)}</span>
          <span
            className={`ml-3 rounded-sm px-1.5 py-0.5 font-display text-xs ${cancelled ? 'border border-stone/50 text-stone' : 'bg-ink text-lime'}`}
          >
            {cancelled ? 'Cancelled' : 'Confirmed'}
          </span>
        </p>
        <p className="mt-1 text-xs text-stone">
          Booked {formatDateTime(booking.booked_at)}
          {booking.cancelled_at && `, cancelled ${formatDateTime(booking.cancelled_at)}`}
        </p>
        {cancel.isError && (
          <div className="mt-3">
            <ErrorNotice error={cancel.error} />
          </div>
        )}
      </div>
      {booking.can_cancel && (
        <div className="col-span-2 flex flex-wrap items-start gap-3 sm:col-span-1 sm:flex-col sm:items-end">
          {confirming ? (
            <>
              <p className="text-sm">Cancel these {tickets(booking.tickets)}? This can't be undone.</p>
              <div className="flex gap-3">
                <Button variant="danger" disabled={cancel.isPending} onClick={() => cancel.mutate()}>
                  {cancel.isPending ? 'Cancelling…' : 'Yes, cancel'}
                </Button>
                <Button variant="secondary" disabled={cancel.isPending} onClick={() => setConfirming(false)}>
                  Keep them
                </Button>
              </div>
            </>
          ) : (
            <Button variant="secondary" onClick={() => setConfirming(true)}>
              Cancel booking
            </Button>
          )}
        </div>
      )}
    </li>
  )
}

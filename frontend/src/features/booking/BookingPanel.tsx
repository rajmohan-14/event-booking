import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { ApiError } from '../../api/client'
import { bookings } from '../../api/endpoints'
import { keys } from '../../api/queryKeys'
import type { Booking, Event } from '../../api/types'
import { Button } from '../../components/Button'
import { ErrorNotice } from '../../components/ErrorNotice'
import { availability, formatPrice } from '../../lib/format'
import { multiplyPrice } from '../../lib/money'

function closedReason(event: Event): string {
  const label = availability(event).label
  if (label === 'Already started') return 'This event has already started, so it can no longer be booked.'
  if (label === 'Sold out') return 'This event is sold out.'
  return "This event can't be booked right now."
}

function plural(n: number): string {
  return `${n} ${n === 1 ? 'ticket' : 'tickets'}`
}

/**
 * Choose 1..seats_available tickets and book them. Each attempt carries an Idempotency-Key
 * tied to its ticket count: retrying the same count after a failure reuses the key, so a
 * booking that did reach the server is returned instead of made twice (ADR-022).
 */
export function BookingPanel({ event }: { event: Event }) {
  const queryClient = useQueryClient()
  const [wanted, setWanted] = useState(1)
  const [attempt, setAttempt] = useState<{ tickets: number; key: string } | null>(null)
  const [booked, setBooked] = useState<Booking | null>(null)

  const max = Math.max(1, event.seats_available)
  const tickets = Math.min(Math.max(1, wanted), max) // seats may drop after a refresh

  const book = useMutation({
    mutationFn: ({ count, key }: { count: number; key: string }) => bookings.book(event.id, count, key),
    onSuccess: (booking) => {
      setBooked(booking)
      setAttempt(null)
      setWanted(1)
      void queryClient.invalidateQueries({ queryKey: keys.event(event.id) })
      void queryClient.invalidateQueries({ queryKey: keys.events })
      void queryClient.invalidateQueries({ queryKey: keys.bookings })
    },
    onError: (error) => {
      // Seats changed under us (sold out, too few left, started): show the real numbers.
      if (error instanceof ApiError && error.status === 409) {
        void queryClient.invalidateQueries({ queryKey: keys.event(event.id) })
      }
    },
  })

  function submit() {
    const key = attempt?.tickets === tickets ? attempt.key : crypto.randomUUID()
    setAttempt({ tickets, key })
    setBooked(null)
    book.mutate({ count: tickets, key })
  }

  function change(next: number) {
    setWanted(next)
    setBooked(null)
    book.reset()
  }

  const open = event.is_bookable

  return (
    <aside aria-labelledby="book-title" className="self-start border border-ink bg-paper p-5">
      <h2 id="book-title" className="text-xl font-medium">
        Book tickets
      </h2>

      {open ? (
        <>
          <label htmlFor="ticket-count" className="mt-5 block font-display text-sm font-medium">
            Tickets
          </label>
          <div className="mt-1.5 flex items-stretch">
            <button
              type="button"
              aria-label="One fewer ticket"
              className="w-11 border border-ink text-lg disabled:border-line disabled:text-stone"
              disabled={tickets <= 1}
              onClick={() => change(tickets - 1)}
            >
              −
            </button>
            <input
              id="ticket-count"
              type="number"
              inputMode="numeric"
              min={1}
              max={max}
              value={tickets}
              onChange={(e) => change(Number.parseInt(e.target.value, 10) || 1)}
              className="w-16 border-y border-ink bg-paper text-center font-mono text-lg"
            />
            <button
              type="button"
              aria-label="One more ticket"
              className="w-11 border border-ink text-lg disabled:border-line disabled:text-stone"
              disabled={tickets >= max}
              onClick={() => change(tickets + 1)}
            >
              +
            </button>
          </div>
          <p className="mt-2 text-sm text-stone">Up to {plural(max)} available.</p>

          <div className="mt-5 flex items-baseline justify-between border-t border-line pt-4">
            <span className="text-stone">Total</span>
            <span data-testid="total" className="font-mono text-2xl">
              {formatPrice(multiplyPrice(event.ticket_price, tickets))}
            </span>
          </div>

          <Button className="mt-5 w-full" disabled={book.isPending} onClick={submit}>
            {book.isPending ? 'Booking…' : `Book ${plural(tickets)}`}
          </Button>
        </>
      ) : (
        <>
          <p className="mt-4 text-stone">{closedReason(event)}</p>
          <Button className="mt-5 w-full" disabled>
            Book
          </Button>
        </>
      )}

      {book.isError && (
        <div className="mt-4">
          <ErrorNotice error={book.error} />
        </div>
      )}
      {booked && (
        <div role="status" className="mt-4 border-l-4 border-lime bg-ink p-4 text-ivory">
          <p>
            You're booked: {plural(booked.tickets)} for {formatPrice(booked.total_price)}.
          </p>
          <Link to="/bookings" className="mt-2 inline-block text-lime underline underline-offset-4">
            See my bookings
          </Link>
        </div>
      )}
    </aside>
  )
}

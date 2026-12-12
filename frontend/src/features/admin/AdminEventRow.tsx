import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { events } from '../../api/endpoints'
import { keys } from '../../api/queryKeys'
import type { EventWithSales } from '../../api/types'
import { Button } from '../../components/Button'
import { buttonClass } from '../../components/buttonClass'
import { ErrorNotice } from '../../components/ErrorNotice'
import { formatDateTime, formatMoney, formatPrice } from '../../lib/format'

type Mode = 'idle' | 'seats' | 'delete'

/** One event in the admin table, with its actions. Actions the server would refuse are hidden. */
export function AdminEventRow({ event, onDone }: { event: EventWithSales; onDone: (message: string) => void }) {
  const queryClient = useQueryClient()
  const [mode, setMode] = useState<Mode>('idle')
  const [seats, setSeats] = useState('10')
  const started = new Date(event.starts_at) <= new Date()
  const editable = !event.is_deleted && !started

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: keys.admin })
    void queryClient.invalidateQueries({ queryKey: keys.events })
    void queryClient.invalidateQueries({ queryKey: keys.event(event.id) })
  }
  const addSeats = useMutation({
    mutationFn: (count: number) => events.addSeats(event.id, count),
    onSuccess: (updated) => {
      setMode('idle')
      refresh()
      onDone(`Added seats to ${updated.name}: ${updated.seats_available} now available.`)
    },
  })
  const remove = useMutation({
    mutationFn: () => events.remove(event.id),
    onSuccess: () => {
      setMode('idle')
      refresh()
      onDone(`Deleted ${event.name}. Its existing bookings are kept.`)
    },
  })

  function submitSeats(e: FormEvent) {
    e.preventDefault()
    addSeats.mutate(Number(seats))
  }

  const seatsValid = /^\d+$/.test(seats) && Number(seats) >= 1 && Number(seats) <= 100_000

  return (
    <tr className="border-t border-line align-top">
      <td className="py-3 pr-4">
        <div className="font-medium">{event.name}</div>
        <div className="font-mono text-xs text-stone">{event.code}</div>
        {event.is_deleted && <span className="mt-1 inline-block rounded-sm border border-stone/50 px-1.5 text-xs text-stone">Deleted</span>}
        {!event.is_deleted && started && <span className="mt-1 inline-block rounded-sm border border-stone/50 px-1.5 text-xs text-stone">Started</span>}
      </td>
      <td className="py-3 pr-4 text-sm whitespace-nowrap">{formatDateTime(event.starts_at)}</td>
      <td className="py-3 pr-4 text-right font-mono text-sm">{formatPrice(event.ticket_price)}</td>
      <td className="py-3 pr-4 text-right font-mono text-sm">
        {event.seats_sold} / {event.total_seats}
      </td>
      <td className="py-3 pr-4 text-right font-mono text-sm">{formatMoney(event.revenue)}</td>
      <td className="py-3">
        {mode === 'idle' && editable && (
          <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
            <Link to={`/admin/events/${event.id}/edit`} className={buttonClass('quiet')} aria-label={`Edit ${event.name}`}>
              Edit
            </Link>
            <button type="button" className="underline underline-offset-4" aria-label={`Add seats to ${event.name}`} onClick={() => setMode('seats')}>
              Add seats
            </button>
            <button type="button" className="text-danger underline underline-offset-4" aria-label={`Delete ${event.name}`} onClick={() => setMode('delete')}>
              Delete
            </button>
          </div>
        )}
        {mode === 'idle' && !event.is_deleted && started && (
          <button type="button" className="text-sm text-danger underline underline-offset-4" aria-label={`Delete ${event.name}`} onClick={() => setMode('delete')}>
            Delete
          </button>
        )}
        {mode === 'seats' && (
          <form onSubmit={submitSeats} className="flex flex-wrap items-center gap-2">
            <label htmlFor={`seats-${event.id}`} className="text-sm">
              Seats to add
            </label>
            <input
              id={`seats-${event.id}`}
              type="number"
              min={1}
              max={100000}
              value={seats}
              onChange={(e) => setSeats(e.target.value)}
              className="w-24 rounded-sm border border-ink/30 bg-paper px-2 py-1.5 font-mono"
            />
            <Button type="submit" disabled={!seatsValid || addSeats.isPending}>
              {addSeats.isPending ? 'Adding…' : 'Add'}
            </Button>
            <Button variant="quiet" onClick={() => setMode('idle')}>
              Cancel
            </Button>
          </form>
        )}
        {mode === 'delete' && (
          <div className="flex flex-col gap-2 text-sm">
            <span>Delete this event? Customers can no longer book it; existing bookings stay.</span>
            <div className="flex gap-2">
              <Button variant="danger" disabled={remove.isPending} onClick={() => remove.mutate()}>
                {remove.isPending ? 'Deleting…' : 'Yes, delete'}
              </Button>
              <Button variant="secondary" onClick={() => setMode('idle')}>
                Keep it
              </Button>
            </div>
          </div>
        )}
        {(addSeats.isError || remove.isError) && (
          <div className="mt-2">
            <ErrorNotice error={addSeats.error ?? remove.error} />
          </div>
        )}
      </td>
    </tr>
  )
}

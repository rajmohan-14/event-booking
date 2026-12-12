import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError } from '../api/client'
import { events } from '../api/endpoints'
import { keys } from '../api/queryKeys'
import type { Event } from '../api/types'
import { CATEGORIES } from '../api/types'
import { Button } from '../components/Button'
import { ErrorNotice } from '../components/ErrorNotice'
import { Field, Input, Select } from '../components/Field'
import { PageMessage } from '../components/PageMessage'
import { Spinner } from '../components/Spinner'
import {
  EVENT_FIELDS,
  emptyEventForm,
  eventEditSchema,
  eventFormSchema,
  eventToForm,
  toCreateBody,
  toUpdateBody,
  type EventFormValues,
} from '../features/admin/eventForm'
import { applyServerErrors } from '../lib/formErrors'

/** Server codes that belong to one field. */
const FIELD_CODES: Record<string, keyof EventFormValues> = {
  EVENT_CODE_TAKEN: 'code',
  EVENT_CODE_RESERVED: 'code',
  EVENT_START_IN_PAST: 'starts_at',
}

export function EventFormPage() {
  const { id } = useParams()
  const existing = useQuery({ queryKey: keys.event(id ?? ''), queryFn: () => events.get(id ?? ''), enabled: Boolean(id) })

  if (!id) return <EventForm />
  if (existing.isPending) return <Spinner label="Loading the event" />
  if (existing.isError) {
    return existing.error instanceof ApiError && existing.error.status === 404 ? (
      <PageMessage title="This event can't be edited">It was deleted, or the link is wrong.</PageMessage>
    ) : (
      <ErrorNotice error={existing.error} onRetry={() => void existing.refetch()} />
    )
  }
  return <EventForm event={existing.data} />
}

function EventForm({ event }: { event?: Event }) {
  const editing = Boolean(event)
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  // Editing never changes seats (that's "Add seats"), so the seats rule must not block it.
  // The code rule also depends on the event's current code (ADR-024).
  const schema = event ? eventEditSchema(event.code) : eventFormSchema
  const form = useForm<EventFormValues>({
    resolver: zodResolver(schema),
    defaultValues: event ? eventToForm(event) : emptyEventForm(),
  })
  const { errors } = form.formState

  const save = useMutation({
    mutationFn: (values: EventFormValues) =>
      event ? events.update(event.id, toUpdateBody(values)) : events.create(toCreateBody(values)),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: keys.admin })
      void queryClient.invalidateQueries({ queryKey: keys.events })
      queryClient.setQueryData(keys.event(saved.id), saved)
      navigate('/admin', { state: { notice: `${editing ? 'Saved' : 'Created'} ${saved.name} (${saved.code}).` } })
    },
    onError: (error) => {
      const field = error instanceof ApiError ? FIELD_CODES[error.code] : undefined
      if (field && error instanceof ApiError) form.setError(field, { message: error.message })
      else applyServerErrors(error, form.setError, EVENT_FIELDS)
    },
  })
  const fieldError = save.error instanceof ApiError && (Boolean(FIELD_CODES[save.error.code]) || save.error.errors.length > 0)

  return (
    <section className="max-w-2xl">
      <Link to="/admin" className="text-sm text-stone underline underline-offset-4">
        Admin
      </Link>
      <h1 className="mt-4 text-4xl font-medium">{editing ? `Edit ${event?.name}` : 'New event'}</h1>
      <form onSubmit={form.handleSubmit((values) => save.mutate(values))} noValidate className="mt-8 grid gap-5 sm:grid-cols-2">
        {save.isError && !fieldError && (
          <div className="sm:col-span-2">
            <ErrorNotice error={save.error} />
          </div>
        )}
        <Field label="Event code" error={errors.code?.message} hint="Unique, e.g. JAZZ-2027. Stored in capitals.">
          {(a) => <Input {...a} className="font-mono uppercase" {...form.register('code')} />}
        </Field>
        <Field label="Category" error={errors.category?.message}>
          {(a) => (
            <Select {...a} {...form.register('category')}>
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c.charAt(0).toUpperCase() + c.slice(1)}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <div className="sm:col-span-2">
          <Field label="Name" error={errors.name?.message}>
            {(a) => <Input {...a} {...form.register('name')} />}
          </Field>
        </div>
        <div className="sm:col-span-2">
          <Field label="Venue" error={errors.venue?.message}>
            {(a) => <Input {...a} {...form.register('venue')} />}
          </Field>
        </div>
        <Field label="Starts at" error={errors.starts_at?.message} hint="In your local time.">
          {(a) => <Input {...a} type="datetime-local" {...form.register('starts_at')} />}
        </Field>
        <Field label="Ticket price (₹)" error={errors.ticket_price?.message} hint="0 for a free event.">
          {(a) => <Input {...a} inputMode="decimal" className="font-mono" {...form.register('ticket_price')} />}
        </Field>
        {editing ? (
          <p className="text-sm text-stone sm:col-span-2">
            Seats: {event?.seats_available} available of {event?.total_seats}. Use "Add seats" on the admin page to add more.
          </p>
        ) : (
          <Field label="Seats" error={errors.seats_available?.message}>
            {(a) => <Input {...a} inputMode="numeric" className="font-mono" {...form.register('seats_available')} />}
          </Field>
        )}
        <div className="sm:col-span-2">
          <Field label="Description (optional)" error={errors.description?.message}>
            {(a) => (
              <textarea
                {...a}
                rows={4}
                className="w-full rounded-sm border border-ink/30 bg-paper px-3 py-2.5 aria-[invalid=true]:border-danger"
                {...form.register('description')}
              />
            )}
          </Field>
        </div>
        <div className="flex gap-3 sm:col-span-2">
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? 'Saving…' : editing ? 'Save changes' : 'Create event'}
          </Button>
          <Link to="/admin" className="self-center underline underline-offset-4">
            Cancel
          </Link>
        </div>
      </form>
    </section>
  )
}

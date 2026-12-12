import { useState, type FormEvent } from 'react'
import { CATEGORIES } from '../../api/types'
import { Button } from '../../components/Button'
import { Field, Input, Select } from '../../components/Field'
import { EMPTY_FILTERS, type Filters } from './filters'

const SORT_LABELS = {
  starts_at: 'Soonest first',
  '-starts_at': 'Latest first',
  ticket_price: 'Price, low to high',
  '-ticket_price': 'Price, high to low',
} as const

function capitalise(word: string): string {
  return word.charAt(0).toUpperCase() + word.slice(1)
}

/** Filters are applied when the form is submitted, so typing doesn't fire a request per key. */
export function SearchFilters({ initial, onApply }: { initial: Filters; onApply: (filters: Filters) => void }) {
  const [draft, setDraft] = useState(initial)
  const [error, setError] = useState<string | null>(null)
  const set = (key: keyof Filters) => (e: { target: { value: string } }) =>
    setDraft((current) => ({ ...current, [key]: e.target.value }))

  function submit(e: FormEvent) {
    e.preventDefault()
    if (draft.from && draft.to && draft.from > draft.to) {
      setError('The "from" date must be on or before the "to" date.')
      return
    }
    if (draft.min_price && draft.max_price && Number(draft.min_price) > Number(draft.max_price)) {
      setError('The lowest price must not be more than the highest.')
      return
    }
    setError(null)
    onApply(draft)
  }

  return (
    <form onSubmit={submit} role="search" aria-label="Find events" className="border-y border-ink py-5">
      <div className="grid gap-4 sm:grid-cols-[2fr_1fr_1fr]">
        <Field label="Event name">{(a) => <Input {...a} value={draft.name} onChange={set('name')} placeholder="e.g. jazz" />}</Field>
        <Field label="Category">
          {(a) => (
            <Select {...a} value={draft.category} onChange={set('category')}>
              <option value="">Any category</option>
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {capitalise(c)}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field label="Sort by">
          {(a) => (
            <Select {...a} value={draft.sort} onChange={set('sort')}>
              {Object.entries(SORT_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          )}
        </Field>
      </div>
      {/* Open by default when any of these is in use, so an active filter is never hidden. */}
      <details className="group mt-4" open={Boolean(initial.venue || initial.from || initial.to || initial.min_price || initial.max_price)}>
        <summary className="cursor-pointer font-display text-sm font-medium select-none">More filters: venue, dates and price</summary>
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <Field label="Venue">{(a) => <Input {...a} value={draft.venue} onChange={set('venue')} placeholder="e.g. Mumbai" />}</Field>
          <Field label="From">{(a) => <Input {...a} type="date" value={draft.from} onChange={set('from')} />}</Field>
          <Field label="To">{(a) => <Input {...a} type="date" value={draft.to} onChange={set('to')} />}</Field>
          <Field label="Lowest price (₹)">
            {(a) => <Input {...a} type="number" min="0" step="0.01" inputMode="decimal" value={draft.min_price} onChange={set('min_price')} />}
          </Field>
          <Field label="Highest price (₹)">
            {(a) => <Input {...a} type="number" min="0" step="0.01" inputMode="decimal" value={draft.max_price} onChange={set('max_price')} />}
          </Field>
        </div>
      </details>
      {error && (
        <p role="alert" className="mt-4 text-danger">
          {error}
        </p>
      )}
      <div className="mt-5 flex flex-wrap gap-3">
        <Button type="submit">Search events</Button>
        <Button
          variant="quiet"
          onClick={() => {
            setDraft(EMPTY_FILTERS)
            setError(null)
            onApply(EMPTY_FILTERS)
          }}
        >
          Clear filters
        </Button>
      </div>
    </form>
  )
}

import type { Category, EventSearch, SortOrder } from '../../api/types'
import { CATEGORIES } from '../../api/types'
import { endOfDay, startOfDay } from '../../lib/dates'

/** The filters as they live in the URL (?name=&category=&from=YYYY-MM-DD...). */
export interface Filters {
  name: string
  venue: string
  category: '' | Category
  from: string
  to: string
  min_price: string
  max_price: string
  sort: SortOrder
}

export const EMPTY_FILTERS: Filters = {
  name: '',
  venue: '',
  category: '',
  from: '',
  to: '',
  min_price: '',
  max_price: '',
  sort: 'starts_at',
}

const SORTS: readonly SortOrder[] = ['starts_at', '-starts_at', 'ticket_price', '-ticket_price']

export function filtersFromParams(params: URLSearchParams): Filters {
  const category = params.get('category') ?? ''
  const sort = params.get('sort') ?? 'starts_at'
  return {
    name: params.get('name') ?? '',
    venue: params.get('venue') ?? '',
    category: (CATEGORIES as readonly string[]).includes(category) ? (category as Category) : '',
    from: params.get('from') ?? '',
    to: params.get('to') ?? '',
    min_price: params.get('min_price') ?? '',
    max_price: params.get('max_price') ?? '',
    sort: (SORTS as readonly string[]).includes(sort) ? (sort as SortOrder) : 'starts_at',
  }
}

export function filtersToParams(filters: Filters, page = 1): URLSearchParams {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value && !(key === 'sort' && value === 'starts_at')) params.set(key, value.trim())
  }
  if (page > 1) params.set('page', String(page))
  return params
}

export function hasFilters(filters: Filters): boolean {
  return filtersToParams(filters).toString() !== ''
}

/** The API's search parameters for these filters. */
export function toSearch(filters: Filters, page: number, pageSize: number): EventSearch {
  return {
    name: filters.name.trim() || undefined,
    venue: filters.venue.trim() || undefined,
    category: filters.category || undefined,
    date_from: filters.from ? startOfDay(filters.from) : undefined,
    date_to: filters.to ? endOfDay(filters.to) : undefined,
    min_price: filters.min_price || undefined,
    max_price: filters.max_price || undefined,
    sort: filters.sort === 'starts_at' ? undefined : filters.sort,
    page,
    page_size: pageSize,
  }
}

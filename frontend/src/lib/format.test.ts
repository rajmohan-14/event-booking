import { describe, expect, it } from 'vitest'
import { availability, formatDateTime, formatMoney, formatPrice } from './format'

const IN = { locale: 'en-IN', timeZone: 'Asia/Kolkata' }

describe('formatPrice', () => {
  it('formats the API decimal string as rupees, with grouping', () => {
    expect(formatPrice('499.00', IN)).toBe('₹499.00')
    expect(formatPrice('12345.50', IN)).toBe('₹12,345.50')
  })

  it('shows a zero price as free', () => {
    expect(formatPrice('0.00', IN)).toBe('Free')
  })
})

describe('formatMoney', () => {
  // Revenue and totals: zero is an amount, not a free ticket.
  it('always shows an amount, including zero', () => {
    expect(formatMoney('0.00', IN)).toBe('₹0.00')
    expect(formatMoney('104264.00', IN)).toBe('₹1,04,264.00')
  })
})

describe('formatDateTime', () => {
  it("shows an event's UTC start in the visitor's time zone", () => {
    const shown = formatDateTime('2027-01-11T14:00:00Z', IN)

    // The day, month, year and local time; separators are the locale's business.
    expect(shown).toMatch(/\b11 Jan\b/)
    expect(shown).toContain('2027')
    expect(shown).toMatch(/7:30\s?pm/i)
  })
})

describe('availability', () => {
  const now = new Date('2027-01-01T00:00:00Z')
  const upcoming = '2027-02-01T18:00:00Z'

  it('lists the seats while plenty remain', () => {
    expect(availability({ seats_available: 120, is_bookable: true, starts_at: upcoming }, now)).toEqual({
      label: '120 seats left',
      tone: 'open',
    })
  })

  it('warns when ten or fewer remain', () => {
    expect(availability({ seats_available: 2, is_bookable: true, starts_at: upcoming }, now)).toEqual({
      label: 'Only 2 seats left',
      tone: 'low',
    })
    expect(availability({ seats_available: 1, is_bookable: true, starts_at: upcoming }, now).label).toBe(
      'Only 1 seat left',
    )
  })

  it('says sold out when no seats remain', () => {
    expect(availability({ seats_available: 0, is_bookable: false, starts_at: upcoming }, now)).toEqual({
      label: 'Sold out',
      tone: 'closed',
    })
  })

  it('says the event has started once its start time has passed', () => {
    expect(
      availability({ seats_available: 30, is_bookable: false, starts_at: '2026-12-31T23:00:00Z' }, now),
    ).toEqual({ label: 'Already started', tone: 'closed' })
  })

  it('trusts the server when it says the event cannot be booked for another reason', () => {
    expect(availability({ seats_available: 30, is_bookable: false, starts_at: upcoming }, now)).toEqual({
      label: 'Not available',
      tone: 'closed',
    })
  })
})

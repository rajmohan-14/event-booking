import { describe, expect, it } from 'vitest'
import { HOME, safeNext } from './redirect'

describe('safeNext: where to go after signing in', () => {
  it.each(['/events/2f1c', '/bookings?view=past', '/admin#events'])('follows a path on this site: %s', (next) => {
    expect(safeNext(next)).toBe(next)
  })

  it.each([
    ['missing', null],
    ['empty', ''],
    ['another site', 'https://evil.example/phish'],
    ['protocol-relative', '//evil.example'],
    ['backslash trick', '/\\evil.example'],
    ['javascript URL', 'javascript:alert(1)'],
    ['relative path', 'events'],
    ['back to login', '/login?next=/events'],
    ['back to register', '/register'],
  ])('falls back to the events page for %s', (_label, next) => {
    expect(safeNext(next)).toBe(HOME)
  })
})

import { http, HttpResponse } from 'msw'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { server } from '../test/server'
import { ApiError, api, resetCookieNamesForTests } from './client'

const SECURE_NAMES = { access_token: '__Host-access_token', csrf_token: '__Host-csrf_token' }
const PLAIN_NAMES = { access_token: 'access_token', csrf_token: 'csrf_token' }

function cookieNames(names = SECURE_NAMES) {
  let calls = 0
  server.use(
    http.get('/api/auth/cookie-names', () => {
      calls += 1
      return HttpResponse.json(names)
    }),
  )
  return () => calls
}

function browserCookies(value: string) {
  vi.spyOn(document, 'cookie', 'get').mockReturnValue(value)
}

function recordRequests() {
  const seen: Request[] = []
  server.events.on('request:start', ({ request }) => {
    if (!request.url.endsWith('/cookie-names')) seen.push(request.clone())
  })
  return seen
}

beforeEach(() => resetCookieNamesForTests())
afterEach(() => {
  vi.restoreAllMocks()
  server.events.removeAllListeners()
})

describe('api()', () => {
  it('parses a JSON response and sends no CSRF header on a read', async () => {
    cookieNames()
    browserCookies('__Host-csrf_token=tok-123')
    const seen = recordRequests()
    server.use(http.get('/api/events', () => HttpResponse.json({ items: [], total: 0 })))

    const body = await api<{ total: number }>('/api/events')

    expect(body.total).toBe(0)
    expect(seen[0]?.headers.get('x-csrf-token')).toBeNull()
  })

  it('sends the CSRF cookie in X-CSRF-Token on a write, by the name the server reports', async () => {
    cookieNames(SECURE_NAMES)
    browserCookies('theme=dark; __Host-csrf_token=tok-123; other=x')
    const seen = recordRequests()
    server.use(http.post('/api/events/e1/book', () => HttpResponse.json({ id: 'b1' }, { status: 201 })))

    await api('/api/events/e1/book', { method: 'POST', body: { tickets: 2 } })

    expect(seen[0]?.headers.get('x-csrf-token')).toBe('tok-123')
    expect(seen[0]?.headers.get('content-type')).toBe('application/json')
    expect(await seen[0]?.json()).toEqual({ tickets: 2 })
  })

  it('uses the unprefixed name in plain-HTTP development', async () => {
    cookieNames(PLAIN_NAMES)
    browserCookies('csrf_token=dev-tok')
    const seen = recordRequests()
    server.use(http.post('/api/auth/logout', () => new HttpResponse(null, { status: 204 })))

    await api('/api/auth/logout', { method: 'POST' })

    expect(seen[0]?.headers.get('x-csrf-token')).toBe('dev-tok')
  })

  it('asks the server for the cookie names only once', async () => {
    const calls = cookieNames()
    browserCookies('__Host-csrf_token=t')
    server.use(http.delete('/api/events/e1', () => new HttpResponse(null, { status: 204 })))

    await api('/api/events/e1', { method: 'DELETE' })
    await api('/api/events/e1', { method: 'DELETE' })

    expect(calls()).toBe(1)
  })

  it('reads the CSRF cookie at request time, so a new sign-in is picked up', async () => {
    cookieNames()
    const seen = recordRequests()
    server.use(http.post('/api/x', () => HttpResponse.json({})))
    browserCookies('__Host-csrf_token=first')
    await api('/api/x', { method: 'POST' })
    vi.spyOn(document, 'cookie', 'get').mockReturnValue('__Host-csrf_token=second')

    await api('/api/x', { method: 'POST' })

    expect(seen.map((r) => r.headers.get('x-csrf-token'))).toEqual(['first', 'second'])
  })

  it('sends the request without the header when there is no CSRF cookie', async () => {
    cookieNames()
    browserCookies('')
    const seen = recordRequests()
    server.use(http.post('/api/x', () => HttpResponse.json({})))

    await api('/api/x', { method: 'POST' })

    expect(seen[0]?.headers.has('x-csrf-token')).toBe(false)
  })

  it('sends cookies with same-origin requests', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    server.use(http.get('/api/auth/me', () => HttpResponse.json({ id: 'u1' })))

    await api('/api/auth/me')

    expect(fetchSpy.mock.calls[0]?.[1]?.credentials).toBe('same-origin')
  })

  it('passes extra headers such as Idempotency-Key', async () => {
    cookieNames()
    browserCookies('__Host-csrf_token=t')
    const seen = recordRequests()
    server.use(http.post('/api/x', () => HttpResponse.json({})))

    await api('/api/x', { method: 'POST', body: {}, headers: { 'Idempotency-Key': 'k-1' } })

    expect(seen[0]?.headers.get('idempotency-key')).toBe('k-1')
  })

  it('resolves to undefined for 204 No Content', async () => {
    cookieNames()
    browserCookies('__Host-csrf_token=t')
    server.use(http.delete('/api/events/e1', () => new HttpResponse(null, { status: 204 })))

    await expect(api('/api/events/e1', { method: 'DELETE' })).resolves.toBeUndefined()
  })
})

describe('errors', () => {
  it('turns a problem-details body into an ApiError with code, detail, request id and field errors', async () => {
    server.use(
      http.get('/api/events/search', () =>
        HttpResponse.json(
          {
            type: 'about:blank',
            title: 'Unprocessable Content',
            status: 422,
            detail: 'The request is invalid.',
            code: 'VALIDATION_ERROR',
            request_id: 'req-9',
            errors: [{ loc: ['query', 'sort'], msg: 'Input should be ...', type: 'enum' }],
          },
          { status: 422, headers: { 'Content-Type': 'application/problem+json' } },
        ),
      ),
    )

    const error = await api('/api/events/search').catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      status: 422,
      code: 'VALIDATION_ERROR',
      message: 'The request is invalid.',
      requestId: 'req-9',
      errors: [{ loc: ['query', 'sort'], msg: 'Input should be ...', type: 'enum' }],
    })
  })

  it('turns an unreadable error response into an ApiError too', async () => {
    server.use(http.get('/api/events', () => new HttpResponse('<html>Bad gateway</html>', { status: 502 })))

    const error = await api('/api/events').catch((e: unknown) => e)

    expect(error).toMatchObject({ status: 502, code: 'UNEXPECTED_RESPONSE' })
  })

  it('turns a network failure into an ApiError with status 0', async () => {
    server.use(http.get('/api/events', () => HttpResponse.error()))

    const error = await api('/api/events').catch((e: unknown) => e)

    expect(error).toMatchObject({ status: 0, code: 'NETWORK_ERROR' })
    expect((error as ApiError).message).toMatch(/connect/i)
  })
})

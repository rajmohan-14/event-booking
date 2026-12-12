/**
 * The one place the app talks to the backend (docs/frontend-api-guide.md).
 *
 * - Same-origin requests to relative /api paths, so the browser sends the HttpOnly session
 *   cookie by itself; the app never sees or stores the token.
 * - Every write (POST, PUT, DELETE) carries X-CSRF-Token: the value of the readable CSRF
 *   cookie, whose name the server reports at GET /api/auth/cookie-names (it is
 *   __Host-csrf_token over HTTPS and csrf_token in plain-HTTP development). It is read at
 *   request time because it changes at every sign-in.
 * - Every failure becomes an ApiError with the server's stable `code`, so callers switch on
 *   codes rather than parse messages.
 */
import { readCookie } from '../lib/cookies'

export interface FieldIssue {
  loc: (string | number)[]
  msg: string
  type: string
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly requestId?: string,
    readonly errors: FieldIssue[] = [],
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE'
  body?: unknown
  headers?: Record<string, string>
}

interface CookieNames {
  access_token: string
  csrf_token: string
}

let cookieNames: Promise<CookieNames> | null = null

function getCookieNames(): Promise<CookieNames> {
  cookieNames ??= request<CookieNames>('/api/auth/cookie-names', {}).catch((error: unknown) => {
    cookieNames = null // try again on the next write
    throw error
  })
  return cookieNames
}

export function resetCookieNamesForTests(): void {
  cookieNames = null
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = options.method ?? 'GET'
  const headers: Record<string, string> = { ...options.headers }
  if (method !== 'GET') {
    const { csrf_token } = await getCookieNames()
    const token = readCookie(csrf_token)
    if (token) headers['X-CSRF-Token'] = token
  }
  return request<T>(path, { ...options, method, headers })
}

async function request<T>(path: string, options: RequestOptions): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json', ...options.headers }
  let body: string | undefined
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(options.body)
  }

  let response: Response
  try {
    response = await fetch(path, {
      method: options.method ?? 'GET',
      headers,
      body,
      credentials: 'same-origin',
    })
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Could not connect to the server. Check your connection and try again.')
  }

  if (response.status === 204) return undefined as T
  if (response.ok) return (await response.json()) as T
  throw await toApiError(response)
}

interface ProblemDetails {
  status?: number
  code?: string
  detail?: string
  title?: string
  request_id?: string
  errors?: FieldIssue[]
}

async function toApiError(response: Response): Promise<ApiError> {
  let problem: ProblemDetails | null = null
  try {
    problem = (await response.json()) as ProblemDetails
  } catch {
    problem = null
  }
  if (!problem || typeof problem.code !== 'string') {
    return new ApiError(
      response.status,
      'UNEXPECTED_RESPONSE',
      `The server answered ${response.status}. Try again in a moment.`,
    )
  }
  return new ApiError(
    response.status,
    problem.code,
    problem.detail ?? problem.title ?? 'Something went wrong.',
    problem.request_id,
    problem.errors ?? [],
  )
}

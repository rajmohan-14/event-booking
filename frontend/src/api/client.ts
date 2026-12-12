/** Stub: specified by client.test.ts, implemented in the next commit. */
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

export async function api<T>(_path: string, _options: RequestOptions = {}): Promise<T> {
  return {} as T
}

export function resetCookieNamesForTests(): void {}

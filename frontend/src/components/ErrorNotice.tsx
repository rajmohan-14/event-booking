import { ApiError } from '../api/client'

/** An error from the API, in words, with the request id to quote in a bug report. */
export function ErrorNotice({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const message =
    error instanceof ApiError ? error.message : 'Something went wrong. Reload the page and try again.'
  const requestId = error instanceof ApiError ? error.requestId : undefined
  return (
    <div role="alert" className="rounded-sm border border-danger/40 bg-paper p-4 text-ink">
      <p>{message}</p>
      <div className="mt-2 flex flex-wrap items-center gap-4 text-sm text-stone">
        {requestId && <span>Reference {requestId}</span>}
        {onRetry && (
          <button type="button" onClick={onRetry} className="text-ink underline underline-offset-4">
            Try again
          </button>
        )}
      </div>
    </div>
  )
}

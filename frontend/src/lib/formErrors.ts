import type { FieldValues, Path, UseFormSetError } from 'react-hook-form'
import { ApiError } from '../api/client'

/**
 * Put a server validation error (422 with `errors`) next to the matching form fields.
 * Returns true if at least one field error was placed; otherwise the caller shows the
 * general message.
 */
export function applyServerErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  fields: readonly Path<T>[],
): boolean {
  if (!(error instanceof ApiError) || error.errors.length === 0) return false
  let placed = false
  for (const issue of error.errors) {
    const field = issue.loc[issue.loc.length - 1]
    if (typeof field === 'string' && (fields as readonly string[]).includes(field)) {
      setError(field as Path<T>, { type: 'server', message: issue.msg })
      placed = true
    }
  }
  return placed
}

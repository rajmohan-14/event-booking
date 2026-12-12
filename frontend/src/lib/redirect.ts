/** Where to send someone after they sign in: only ever a path on this site. */
export const HOME = '/events'

const AUTH_PAGES = ['/login', '/register']

export function safeNext(next: string | null | undefined): string {
  if (!next || !next.startsWith('/') || next.startsWith('//') || next.includes('\\')) return HOME
  const path = next.split(/[?#]/)[0] ?? ''
  if (AUTH_PAGES.includes(path)) return HOME
  return next
}

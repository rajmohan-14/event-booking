import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'
import { PageMessage } from '../components/PageMessage'
import { Spinner } from '../components/Spinner'
import { useAuth } from './useAuth'

/** Signed-in users only; everyone else goes to /login?next=<where they were going>. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { status } = useAuth()
  const location = useLocation()
  if (status === 'loading') return <Spinner label="Checking your session" />
  if (status === 'signed-out') {
    const next = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/login?next=${next}`} replace />
  }
  return children
}

/** Admins only. Customers see why, rather than a blank page. */
export function RequireAdmin({ children }: { children: ReactNode }) {
  const { isAdmin } = useAuth()
  return (
    <RequireAuth>
      {isAdmin ? (
        children
      ) : (
        <PageMessage title="Admins only">
          This area is for event organisers. Your account can browse and book events.
        </PageMessage>
      )}
    </RequireAuth>
  )
}

/** Sign-in pages: someone already signed in goes straight on. */
export function RedirectIfSignedIn({ to, children }: { to: string; children: ReactNode }) {
  const { status } = useAuth()
  if (status === 'loading') return <Spinner label="Checking your session" />
  if (status === 'signed-in') return <Navigate to={to} replace />
  return children
}

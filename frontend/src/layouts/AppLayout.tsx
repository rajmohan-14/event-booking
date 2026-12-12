import { Link, NavLink, Outlet, useNavigate } from 'react-router'
import { useAuth, useLogout } from '../auth/useAuth'

const navLink = ({ isActive }: { isActive: boolean }) =>
  `py-1 border-b-2 ${isActive ? 'border-lime' : 'border-transparent hover:border-ivory/40'}`

export function AppLayout() {
  const { user, isAdmin } = useAuth()
  const logout = useLogout()
  const navigate = useNavigate()

  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:bg-lime focus:p-2">
        Skip to content
      </a>
      <header className="bg-ink text-ivory">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-8 gap-y-3 px-5 py-4">
          <Link to="/" className="flex items-center gap-2 font-display text-xl font-bold tracking-tight">
            <span className="size-3 rounded-full bg-lime" aria-hidden="true" />
            Lumen
          </Link>
          {user && (
            <nav aria-label="Main" className="flex gap-6 font-display text-sm">
              <NavLink to="/events" className={navLink}>
                Events
              </NavLink>
              <NavLink to="/bookings" className={navLink}>
                My bookings
              </NavLink>
              {isAdmin && (
                <NavLink to="/admin" className={navLink}>
                  Admin
                </NavLink>
              )}
            </nav>
          )}
          <div className="ml-auto flex items-center gap-4 font-display text-sm">
            {user ? (
              <>
                <span className="hidden text-ivory/70 sm:inline">{user.full_name}</span>
                <button
                  type="button"
                  className="underline underline-offset-4"
                  disabled={logout.isPending}
                  onClick={() => logout.mutate(undefined, { onSuccess: () => navigate('/') })}
                >
                  Sign out
                </button>
              </>
            ) : (
              <>
                <Link to="/login" className="underline underline-offset-4">
                  Sign in
                </Link>
                <Link to="/register" className="rounded-sm bg-lime px-3 py-1.5 font-medium text-ink">
                  Create account
                </Link>
              </>
            )}
          </div>
        </div>
      </header>
      <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-5 pb-20 pt-8">
        <Outlet />
      </main>
      <footer className="border-t border-line">
        <div className="mx-auto max-w-6xl px-5 py-6 text-sm text-stone">
          Lumen, an event booking app built for the Incubyte TDD kata.
        </div>
      </footer>
    </div>
  )
}

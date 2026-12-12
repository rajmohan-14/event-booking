import { Link, useNavigate } from 'react-router'
import { ApiError } from '../api/client'
import { useAuth, useLogin } from '../auth/useAuth'
import { buttonClass } from '../components/buttonClass'
import { Button } from '../components/Button'
import { ErrorNotice } from '../components/ErrorNotice'
import { Poster } from '../components/Poster'

/** Published demo accounts (created by `python -m app.cli seed-demo`; see the README). */
const DEMO_ACCOUNTS = [
  { label: 'Try as a customer', email: 'evaluator@lumen.demo', password: 'lumen-evaluator', to: '/events' },
  { label: 'Try as an admin', email: 'admin@lumen.demo', password: 'lumen-admin-demo', to: '/admin' },
] as const

const SHOW_DEMO = import.meta.env.VITE_DEMO_ACCOUNTS !== 'false'

export function LandingPage() {
  const { user } = useAuth()
  const login = useLogin()
  const navigate = useNavigate()
  const demoMissing = login.error instanceof ApiError && login.error.code === 'INVALID_CREDENTIALS'

  return (
    <div className="grid items-center gap-12 py-6 lg:grid-cols-[1.1fr_1fr]">
      <section>
        <h1 className="font-serif text-6xl leading-[0.95] font-normal tracking-normal sm:text-7xl">
          Find a seat at the next show.
        </h1>
        <p className="mt-6 max-w-lg text-lg text-stone">
          Concerts, talks, matches and plays. See what's coming up, book tickets in a few taps, and keep
          every booking in one place.
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          {user ? (
            <Link to="/events" className={buttonClass('primary')}>
              Browse events
            </Link>
          ) : (
            <>
              <Link to="/register" className={buttonClass('primary')}>
                Create an account
              </Link>
              <Link to="/login?next=%2Fevents" className={buttonClass('secondary')}>
                Sign in to see what's on
              </Link>
            </>
          )}
        </div>

        {SHOW_DEMO && !user && (
          <aside aria-labelledby="demo-title" className="mt-12 max-w-lg border-t border-line pt-6">
            <h2 id="demo-title" className="text-lg font-medium">
              Reviewing this project?
            </h2>
            <p className="mt-1 text-stone">
              Sign in with a demo account that already has events and bookings. They use the same sign-in as
              everyone else.
            </p>
            <div className="mt-4 flex flex-wrap gap-3">
              {DEMO_ACCOUNTS.map((account) => (
                <Button
                  key={account.email}
                  variant="secondary"
                  disabled={login.isPending}
                  onClick={() =>
                    login.mutate(
                      { email: account.email, password: account.password },
                      { onSuccess: () => navigate(account.to) },
                    )
                  }
                >
                  {account.label}
                </Button>
              ))}
            </div>
            <p className="mt-3 text-sm text-stone">
              <span className="font-mono">evaluator@lumen.demo</span> /{' '}
              <span className="font-mono">lumen-evaluator</span>, and{' '}
              <span className="font-mono">admin@lumen.demo</span> /{' '}
              <span className="font-mono">lumen-admin-demo</span>
            </p>
            {demoMissing && (
              <p role="alert" className="mt-3 text-danger">
                The demo accounts don't exist on this server yet. Run{' '}
                <code className="font-mono">python -m app.cli seed-demo</code> in the backend, then try again.
              </p>
            )}
            {login.error && !demoMissing && (
              <div className="mt-3">
                <ErrorNotice error={login.error} />
              </div>
            )}
          </aside>
        )}
      </section>

      <div className="relative mx-auto hidden h-[440px] w-full max-w-md sm:block" aria-hidden="true">
        <Poster code="LIVE MUSIC" category="concert" className="absolute left-0 top-12 w-52 -rotate-6 border border-ink" />
        <Poster code="THEATRE" category="theatre" className="absolute left-40 top-0 w-52 rotate-3 border border-ink" />
        <Poster code="MATCH DAY" category="sports" className="absolute left-20 top-56 w-44 -rotate-2 border border-ink" />
      </div>
    </div>
  )
}

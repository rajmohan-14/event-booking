import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { server } from '../test/server'
import { adminUser, authResponse, cookieNames, customer, listedEvents, problem, signedInAs } from '../test/fixtures'
import { renderApp } from '../test/render'

function loginSucceeds(user = customer) {
  let body: unknown = null
  server.use(
    cookieNames,
    listedEvents(),
    http.post('/api/auth/login', async ({ request }) => {
      body = await request.json()
      return HttpResponse.json(authResponse(user))
    }),
  )
  return () => body
}

describe('protected pages', () => {
  it('send a signed-out visitor to sign in, remembering where they were going', async () => {
    server.use(signedInAs(null))

    const app = renderApp('/events?category=concert')

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    expect(app.location().pathname).toBe('/login')
    expect(new URLSearchParams(app.location().search).get('next')).toBe('/events?category=concert')
  })

  it('show the page to a signed-in user', async () => {
    server.use(signedInAs(customer), listedEvents())

    renderApp('/events')

    expect(await screen.findByRole('heading', { name: 'Upcoming events' })).toBeInTheDocument()
  })
})

describe('signing in', () => {
  it('returns the user to the page they wanted', async () => {
    server.use(signedInAs(null))
    const sent = loginSucceeds()
    const app = renderApp('/login?next=%2Fevents')
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Email'), 'raj@example.com')
    await user.type(screen.getByLabelText('Password'), 'correct horse battery')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('heading', { name: 'Upcoming events' })).toBeInTheDocument()
    expect(app.location().pathname).toBe('/events')
    expect(sent()).toEqual({ email: 'raj@example.com', password: 'correct horse battery' })
  })

  it("updates the header straight away: the user's name and Sign out", async () => {
    server.use(signedInAs(null))
    loginSucceeds()
    renderApp('/login')
    const user = userEvent.setup()
    await user.type(await screen.findByLabelText('Email'), 'raj@example.com')
    await user.type(screen.getByLabelText('Password'), 'pw')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('button', { name: 'Sign out' })).toBeInTheDocument()
    expect(screen.getByText('Raj Mohan')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Sign in' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'My bookings' })).toBeInTheDocument()
  })

  it('updates the header after registering, too', async () => {
    server.use(
      signedInAs(null),
      cookieNames,
      listedEvents(),
      http.post('/api/auth/register', () => HttpResponse.json(authResponse(customer), { status: 201 })),
    )
    renderApp('/register')
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Your name'), 'Raj Mohan')
    await user.type(screen.getByLabelText('Email'), 'raj@example.com')
    await user.type(screen.getByLabelText('Password'), 'correct horse battery')
    await user.click(screen.getByRole('button', { name: 'Create account' }))

    expect(await screen.findByRole('button', { name: 'Sign out' })).toBeInTheDocument()
  })

  it('ignores a next link that points to another site', async () => {
    server.use(signedInAs(null))
    loginSucceeds()
    const app = renderApp('/login?next=https%3A%2F%2Fevil.example')
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Email'), 'raj@example.com')
    await user.type(screen.getByLabelText('Password'), 'pw')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    await waitFor(() => expect(app.location().pathname).toBe('/events'))
  })

  it('explains wrong credentials without saying which part was wrong', async () => {
    server.use(
      signedInAs(null),
      cookieNames,
      http.post('/api/auth/login', () => problem(401, 'INVALID_CREDENTIALS', 'Invalid email or password.')),
    )
    renderApp('/login')
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Email'), 'raj@example.com')
    await user.type(screen.getByLabelText('Password'), 'wrong')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('alert')).toHaveTextContent("That email and password don't match an account")
  })

  it('asks for both fields before calling the server', async () => {
    server.use(signedInAs(null))
    renderApp('/login')
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Sign in' }))

    expect(await screen.findByText('Enter your email address.')).toBeInTheDocument()
    expect(screen.getByText('Enter your password.')).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toHaveAttribute('aria-invalid', 'true')
  })

  it('sends someone already signed in on to the page in next, not always to the events', async () => {
    server.use(signedInAs(customer), http.get('/api/bookings/me', () => HttpResponse.json({ items: [], page: 1, page_size: 10, total: 0 })))

    const app = renderApp('/login?next=%2Fbookings%3Fview%3Dpast')

    await waitFor(() => expect(app.location().pathname).toBe('/bookings'))
    expect(app.location().search).toBe('?view=past')
  })

  it('skips the form for someone already signed in', async () => {
    server.use(signedInAs(customer), listedEvents())

    const app = renderApp('/login')

    await waitFor(() => expect(app.location().pathname).toBe('/events'))
  })
})

describe('registering', () => {
  it('signs the new user in and continues', async () => {
    server.use(
      signedInAs(null),
      cookieNames,
      http.post('/api/auth/register', () => HttpResponse.json(authResponse(customer), { status: 201 })),
      listedEvents(),
    )
    const app = renderApp('/register')
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Your name'), 'Raj Mohan')
    await user.type(screen.getByLabelText('Email'), 'raj@example.com')
    await user.type(screen.getByLabelText('Password'), 'correct horse battery')
    await user.click(screen.getByRole('button', { name: 'Create account' }))

    await waitFor(() => expect(app.location().pathname).toBe('/events'))
  })

  it('points to sign-in when the email is already registered', async () => {
    server.use(
      signedInAs(null),
      cookieNames,
      http.post('/api/auth/register', () =>
        problem(409, 'EMAIL_ALREADY_REGISTERED', 'An account with this email already exists.'),
      ),
    )
    renderApp('/register')
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Your name'), 'Raj')
    await user.type(screen.getByLabelText('Email'), 'raj@example.com')
    await user.type(screen.getByLabelText('Password'), 'correct horse battery')
    await user.click(screen.getByRole('button', { name: 'Create account' }))

    expect(await screen.findByText(/already exists\. Sign in instead/)).toBeInTheDocument()
  })

  it('checks the password length the API requires', async () => {
    server.use(signedInAs(null))
    renderApp('/register')
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Password'), 'short')
    await user.click(screen.getByRole('button', { name: 'Create account' }))

    expect(await screen.findByText('Use at least 8 characters.')).toBeInTheDocument()
  })
})

describe('header', () => {
  it('shows the admin area only to admins', async () => {
    server.use(signedInAs(adminUser), listedEvents())
    renderApp('/events')

    expect(await screen.findByRole('link', { name: 'Admin' })).toBeInTheDocument()
  })

  it('hides the admin area from customers', async () => {
    server.use(signedInAs(customer), listedEvents())
    renderApp('/events')

    await screen.findByRole('link', { name: 'My bookings' })
    expect(screen.queryByRole('link', { name: 'Admin' })).not.toBeInTheDocument()
  })

  it('signs out through the API and returns to the home page', async () => {
    let loggedOut = false
    server.use(
      signedInAs(customer),
      cookieNames,
      listedEvents(),
      http.post('/api/auth/logout', () => {
        loggedOut = true
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const app = renderApp('/events')
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Sign out' }))

    await waitFor(() => expect(app.location().pathname).toBe('/'))
    expect(loggedOut).toBe(true)
    expect(await screen.findByRole('link', { name: 'Sign in' })).toBeInTheDocument()
  })
})

describe('landing page', () => {
  it('tells the reviewer how to create the demo accounts when they are missing', async () => {
    server.use(
      signedInAs(null),
      cookieNames,
      http.post('/api/auth/login', () => problem(401, 'INVALID_CREDENTIALS', 'Invalid email or password.')),
    )
    renderApp('/')
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Try as a customer' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('python -m app.cli seed-demo')
  })
})

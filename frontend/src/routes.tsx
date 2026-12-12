import type { RouteObject } from 'react-router'
import { RedirectIfSignedIn, RequireAdmin, RequireAuth } from './auth/guards'
import { AppLayout } from './layouts/AppLayout'
import { AdminPage } from './pages/AdminPage'
import { EventDetailPage } from './pages/EventDetailPage'
import { EventFormPage } from './pages/EventFormPage'
import { EventsPage } from './pages/EventsPage'
import { LandingPage } from './pages/LandingPage'
import { LoginPage } from './pages/LoginPage'
import { MyBookingsPage } from './pages/MyBookingsPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { RegisterPage } from './pages/RegisterPage'

export const routes: RouteObject[] = [
  {
    element: <AppLayout />,
    children: [
      { path: '/', element: <LandingPage /> },
      {
        path: '/login',
        element: (
          <RedirectIfSignedIn to="/events">
            <LoginPage />
          </RedirectIfSignedIn>
        ),
      },
      {
        path: '/register',
        element: (
          <RedirectIfSignedIn to="/events">
            <RegisterPage />
          </RedirectIfSignedIn>
        ),
      },
      {
        path: '/events',
        element: (
          <RequireAuth>
            <EventsPage />
          </RequireAuth>
        ),
      },
      {
        path: '/events/:id',
        element: (
          <RequireAuth>
            <EventDetailPage />
          </RequireAuth>
        ),
      },
      {
        path: '/bookings',
        element: (
          <RequireAuth>
            <MyBookingsPage />
          </RequireAuth>
        ),
      },
      {
        path: '/admin',
        element: (
          <RequireAdmin>
            <AdminPage />
          </RequireAdmin>
        ),
      },
      {
        path: '/admin/events/new',
        element: (
          <RequireAdmin>
            <EventFormPage />
          </RequireAdmin>
        ),
      },
      {
        path: '/admin/events/:id/edit',
        element: (
          <RequireAdmin>
            <EventFormPage />
          </RequireAdmin>
        ),
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]

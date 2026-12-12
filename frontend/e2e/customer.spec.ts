import { expect, test } from '@playwright/test'
import { PASSWORD, registerNewCustomer } from './helpers'

test('a visitor registers, finds an event, books, sees and cancels the booking, and signs out', async ({ page }) => {
  // Protected pages send a visitor to sign in, remembering where they were going.
  await page.goto('/bookings')
  await expect(page).toHaveURL(/\/login\?next=%2Fbookings/)

  const email = await registerNewCustomer(page)

  // Discover and filter: the real seeded catalogue.
  await page.getByLabel('Category').selectOption('concert')
  await page.getByRole('button', { name: 'Search events' }).click()
  await expect(page).toHaveURL(/category=concert/)
  const card = page.getByRole('link', { name: 'Midnight Sonata' })
  await expect(card).toBeVisible()
  await card.click()

  // Book two tickets; the seat count on the page drops by two.
  await expect(page.getByRole('heading', { name: 'Midnight Sonata' })).toBeVisible()
  const before = Number((await page.getByText(/seats left/).textContent())?.match(/\d+/)?.[0])
  await page.getByRole('button', { name: 'One more ticket' }).click()
  await page.getByRole('button', { name: 'Book 2 tickets' }).click()
  await expect(page.getByRole('status')).toContainText("You're booked: 2 tickets")
  await expect(page.getByText(`${before - 2} seats left`)).toBeVisible()

  // My Bookings lists it; cancel it; it moves to Cancelled.
  await page.getByRole('link', { name: 'See my bookings' }).click()
  const row = page.getByRole('listitem').filter({ hasText: 'Midnight Sonata' })
  await expect(row.getByText('Confirmed', { exact: true })).toBeVisible()
  await row.getByRole('button', { name: 'Cancel booking' }).click()
  await row.getByRole('button', { name: 'Yes, cancel' }).click()
  await expect(page.getByRole('status')).toContainText('2 seats have been returned to Midnight Sonata')
  await page.getByRole('tab', { name: 'Cancelled' }).click()
  await expect(page.getByRole('listitem').filter({ hasText: 'Midnight Sonata' }).getByText('Cancelled', { exact: true })).toBeVisible()

  // Sign out, then sign back in and land where we wanted to go.
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('link', { name: 'Sign in', exact: true })).toBeVisible()
  await page.goto('/bookings?view=cancelled')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/\/bookings\?view=cancelled/)
  await expect(page.getByRole('heading', { name: 'My bookings' })).toBeVisible()
})

test('a sold-out event cannot be booked, and customers cannot open the admin area', async ({ page }) => {
  await registerNewCustomer(page)

  await page.getByLabel('Event name').fill('Last Laugh')
  await page.getByRole('button', { name: 'Search events' }).click()
  await page.getByRole('link', { name: 'The Last Laugh' }).click()
  await expect(page.getByText('This event is sold out.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Book' })).toBeDisabled()

  await page.goto('/admin')
  await expect(page.getByRole('heading', { name: 'Admins only' })).toBeVisible()
})

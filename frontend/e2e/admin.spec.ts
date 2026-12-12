import { expect, test } from '@playwright/test'
import { daysFromNow, signInAsDemoAdmin, unique } from './helpers'

test('an admin creates, edits, adds seats to and deletes an event', async ({ page }) => {
  const code = `E2E-${unique()}`.slice(0, 32)
  const name = `E2E Night ${code.slice(4)}`
  await signInAsDemoAdmin(page)

  // Create
  await page.getByRole('link', { name: 'New event' }).click()
  await page.getByLabel('Event code').fill(code)
  await page.getByLabel('Category').selectOption('workshop')
  await page.getByLabel('Name').fill(name)
  await page.getByLabel('Venue').fill('Studio 4, Pune')
  await page.getByLabel('Starts at').fill(daysFromNow(20))
  await page.getByLabel('Ticket price (₹)').fill('350')
  await page.getByLabel('Seats').fill('25')
  await page.getByRole('button', { name: 'Create event' }).click()
  await expect(page.getByRole('status')).toContainText(`Created ${name} (${code})`)

  // A duplicate code is refused next to the field.
  await page.getByRole('link', { name: 'New event' }).click()
  await page.getByLabel('Event code').fill(code)
  await page.getByLabel('Name').fill('Duplicate')
  await page.getByLabel('Venue').fill('Anywhere')
  await page.getByLabel('Starts at').fill(daysFromNow(21))
  await page.getByLabel('Ticket price (₹)').fill('10')
  await page.getByLabel('Seats').fill('5')
  await page.getByRole('button', { name: 'Create event' }).click()
  await expect(page.getByText('Another event already uses this code.')).toBeVisible()
  await page.getByRole('link', { name: 'Cancel' }).click()

  // Edit
  await page.getByRole('link', { name: `Edit ${name}` }).click()
  await page.getByLabel('Name').fill(`${name} (moved)`)
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(page.getByRole('status')).toContainText(`Saved ${name} (moved)`)

  // Add seats
  await page.getByRole('button', { name: `Add seats to ${name} (moved)` }).click()
  await page.getByLabel('Seats to add').fill('5')
  await page.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(page.getByRole('status')).toContainText('30 now available')

  // Customers see it in search
  await page.goto(`/events?name=${encodeURIComponent(name)}`)
  await expect(page.getByRole('link', { name: `${name} (moved)` })).toBeVisible()

  // Delete; it disappears from the listing.
  await page.goto('/admin')
  await page.getByRole('button', { name: `Delete ${name} (moved)` }).click()
  await page.getByRole('button', { name: 'Yes, delete' }).click()
  await expect(page.getByRole('status')).toContainText(`Deleted ${name} (moved)`)
  await page.goto(`/events?name=${encodeURIComponent(name)}`)
  await expect(page.getByRole('heading', { name: 'No events match these filters' })).toBeVisible()
})

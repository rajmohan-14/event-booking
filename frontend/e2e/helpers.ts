import { expect, type Page } from '@playwright/test'

export const PASSWORD = 'correct horse battery'

/** A unique suffix, so every run creates its own users and events. */
export function unique(): string {
  return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`.toUpperCase()
}

export async function registerNewCustomer(page: Page): Promise<string> {
  const email = `e2e-${unique().toLowerCase()}@example.com`
  await page.goto('/register')
  await page.getByLabel('Your name').fill('E2E Customer')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('heading', { name: 'Upcoming events' })).toBeVisible()
  return email
}

export async function signInAsDemoAdmin(page: Page): Promise<void> {
  await page.goto('/')
  await page.getByRole('button', { name: 'Try as an admin' }).click()
  await expect(page.getByRole('heading', { name: 'Admin', exact: true })).toBeVisible()
}

/** A datetime-local value `days` from now at 19:30. */
export function daysFromNow(days: number): string {
  const d = new Date(Date.now() + days * 86_400_000)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T19:30`
}

import { expect, test } from '@playwright/test'
import { registerNewCustomer } from './helpers'

test('on a phone, a customer can find an event and reach the Book button', async ({ page }) => {
  await registerNewCustomer(page)
  await page.getByRole('link', { name: 'Open Source Saturday' }).click()
  const book = page.getByRole('button', { name: 'Book 1 ticket' })
  await book.scrollIntoViewIfNeeded()
  await expect(book).toBeVisible()
  await expect(book).toBeEnabled()
  // Nothing on the page is wider than the screen.
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(0)
})

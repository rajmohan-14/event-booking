import { describe, expect, it } from 'vitest'
import { multiplyPrice } from './money'

describe('multiplyPrice: exact totals from decimal strings', () => {
  it.each([
    ['499.00', 2, '998.00'],
    ['19.99', 3, '59.97'],
    ['0.10', 3, '0.30'], // 0.1 * 3 in floating point is 0.30000000000000004
    ['0.00', 5, '0.00'],
    ['1234.5', 1, '1234.50'],
    ['99999999.99', 7, '699999999.93'],
  ])('%s x %i = %s', (price, quantity, total) => {
    expect(multiplyPrice(price, quantity)).toBe(total)
  })
})

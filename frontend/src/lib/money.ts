/**
 * Exact money arithmetic on the API's decimal strings, in whole paise: floating point would
 * turn 0.10 x 3 into 0.30000000000000004. Display totals only; the server computes the real one.
 */
function toPaise(price: string): bigint {
  const [rupees = '0', paise = ''] = price.trim().split('.')
  return BigInt(rupees) * 100n + BigInt(paise.padEnd(2, '0').slice(0, 2) || '0')
}

export function multiplyPrice(price: string, quantity: number): string {
  const total = toPaise(price) * BigInt(quantity)
  return `${total / 100n}.${String(total % 100n).padStart(2, '0')}`
}

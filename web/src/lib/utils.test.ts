import { expect, test } from 'vitest'
import { cn } from './utils'

test('cn drops false values, and the last Tailwind class of a group wins', () => {
  expect(cn('p-2 text-sm', false, 'p-4')).toBe('text-sm p-4')
})

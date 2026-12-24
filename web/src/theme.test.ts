import { afterEach, expect, test, vi } from 'vitest'
import { applyTheme, readTheme, saveTheme } from './theme'

afterEach(() => {
  vi.restoreAllMocks()
  applyTheme('system')
})

test('the stored theme comes back, and the theme works when the storage throws', () => {
  saveTheme('light')
  expect(readTheme()).toBe('light')
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('denied') })
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('denied') })
  expect(readTheme()).toBe('system')
  saveTheme('dark')
  expect(document.documentElement.getAttribute('data-theme')).toBe('dark')
})

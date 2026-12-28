import { render } from '@testing-library/react'
import { expect, test } from 'vitest'
import { Time } from './Time'

test('the hidden UTC text is positioned inside its time element, so it cannot widen the page', () => {
  const { container } = render(<Time iso="2026-12-04T10:00:00Z" />)
  const time = container.querySelector('time')!
  const hidden = time.querySelector('.sr-only')!
  expect(hidden.textContent).toBe(' (2026-12-04 10:00:00 UTC)')
  // sr-only is an absolute box. It uses the nearest positioned ancestor. With none, it can get out of a scroll box.
  expect(time.className).toMatch(/^relative /)
  // The CSP blocks a style attribute in HTML.
  expect(container.querySelector('[style]')).toBeNull()
})

test('the local time shows the short name of the local time zone', () => {
  const iso = '2026-12-28T19:00:22Z'
  const zone = new Intl.DateTimeFormat(undefined, { timeZoneName: 'short' }).formatToParts(new Date(iso))
    .find((part) => part.type === 'timeZoneName')!.value
  const { container } = render(<Time iso={iso} />)
  const time = container.querySelector('time')!
  const [local, name] = [...time.querySelectorAll('.whitespace-nowrap')].map((span) => span.textContent)
  // ICU versions differ in the space before AM or PM (U+202F or a plain space), so compare plain spaces.
  const plain = (text: string | null | undefined) => text?.replace(/\s/gu, ' ')
  expect([plain(local), name]).toEqual([plain(new Date(iso).toLocaleString()), zone])
  // A narrow card can put the zone on the next line. A table cell keeps the time on one line.
  expect(time.textContent).toBe(`${local} ${zone} (2026-12-28 19:00:22 UTC)`)
  expect(time.className).toContain('whitespace-normal in-[td]:whitespace-nowrap')
})

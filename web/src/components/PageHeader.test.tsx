import { screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { KeysPage } from '../pages/KeysPage'
import { LogPage } from '../pages/LogPage'
import { PlaygroundPage } from '../pages/PlaygroundPage'
import { ProxiesPage } from '../pages/ProxiesPage'
import { renderWithClient } from '../testing'
import { PageHeader } from './PageHeader'

test('the header has the title, the subtitle, the action and a 44 px gap to the content', () => {
  renderWithClient(<PageHeader title="Keys" subtitle="All keys." action={<button>Create key</button>} />)
  const root = screen.getByRole('heading', { level: 1, name: 'Keys' }).closest('[data-slot=page-header]')!
  expect(root.className).toContain('mb-11')
  expect(root.textContent).toBe('KeysAll keys.Create key')
})

test('a status line fills the gap under the header', () => {
  renderWithClient(<PageHeader title="Keys" subtitle="All keys." status="Saved." />)
  const root = screen.getByRole('status').closest('[data-slot=page-header]')!
  expect(root.className).not.toContain('mb-11')
})

test.each([
  ['Keys', KeysPage, 'API keys for /api/v1/. You see a full key one time only.'],
  ['Proxies', ProxiesPage, 'Requests use the enabled proxies of the pool. Test a proxy after you add it.'],
  ['Playground', PlaygroundPage, 'Run one scrape with no API key. It does not count as usage.'],
  ['Log', LogPage, 'One row for each request, newest first.'],
])('the %s page uses the shared header and keeps its subtitle', (name, Page, subtitle) => {
  vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
  renderWithClient(<Page />)
  const title = screen.getByRole('heading', { level: 1, name })
  expect(title.closest('[data-slot=page-header]')).not.toBeNull()
  expect(title.nextElementSibling?.textContent).toBe(subtitle)
})

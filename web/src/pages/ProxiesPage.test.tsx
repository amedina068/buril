import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'
import { answers, renderWithClient } from '../testing'
import { ProxiesPage } from './ProxiesPage'

const row = {
  id: 7, label: 'Home <img src=x onerror=alert(1)>', display: 'http://user:***@proxy.example.com:8080',
  country: 'us', premium: true, enabled: true, last_check_at: null, last_check_ok: null,
  last_check_error: null, last_exit_ip: null, created_at: '2026-12-01T10:00:00Z', error: null,
}
const lost = { ...row, id: 8, label: 'Old', error: 'Cannot decrypt this proxy. Add it again.' }
const REASON = 'Proxy authentication failed'
const COUNTRY = 'Use two letters, for example us.'
const body = (fetch: ReturnType<typeof answers>, call: number) =>
  JSON.parse(fetch.mock.calls[call]![1].body)
// The Dialog sends the focus to the heading of <main> when its trigger is gone.
const renderPage = () => renderWithClient(<main><ProxiesPage /></main>)

test('a test keeps the focus, sends one request, announces the reason, and an unreadable row says so', async () => {
  const failed = { ...row, last_check_at: '2026-12-02T10:00:00Z', last_check_ok: false, last_check_error: REASON }
  const fetch = answers([200, [row, lost]], [200, { ok: false, exit_ip: null, latency_ms: 40, reason: REASON }],
    [200, [failed, lost]])
  renderPage()
  const region = await screen.findByRole('region', { name: 'Proxies' })
  const cell = within(region).getByText(lost.error)
  expect(document.querySelector('img')).toBeNull()
  expect([region.className, region.getAttribute('tabindex')]).toEqual(['table-scroll', '0'])
  expect(region.querySelector('table')).not.toBeNull()
  expect(within(region).getAllByRole('columnheader').map((th) => th.textContent))
    .toEqual(['Label', 'Proxy', 'Country', 'Premium proxy', 'Enabled', 'Last check', 'Actions'])
  expect(within(cell.closest('tr')!).getByRole('button', { name: 'Test Old' }).getAttribute('aria-disabled')).toBe('true')
  const status = screen.getByRole('status')
  const button = within(region).getByRole('button', { name: `Test ${row.label}` })
  button.focus()
  fireEvent.click(button)
  fireEvent.click(button)
  expect(within(region).getByRole('button', { name: `Testing… ${row.label}` })).toBe(button)
  expect(button.querySelector('svg')?.getAttribute('aria-hidden')).toBe('true')
  expect(button.getAttribute('aria-disabled')).toBe('true')
  expect(document.activeElement).toBe(button)
  await waitFor(() => expect(status.textContent).toBe(`${row.label}: the test failed. ${REASON}`))
  expect(status.className).toContain('before:bg-garnet')
  expect(fetch.mock.calls[1]![0]).toBe('/admin/api/proxies/7/test')
  await waitFor(() => expect(screen.getByRole('row', { name: /Home/ }).textContent).toMatch(`Failed: ${REASON}`))
  expect(fetch).toHaveBeenCalledTimes(3)
  expect(document.activeElement).toBe(button)
})

test('add warns, sends one request, shows a 422 at the field, and announces the result', async () => {
  const fetch = answers([200, []], [422, { message: COUNTRY, field: 'country' }], [201, row], [200, [row]])
  renderPage()
  await screen.findByText(/Requests go direct/)
  fireEvent.click(screen.getByRole('button', { name: 'Add proxy' }))
  expect(screen.getByRole('dialog', { name: 'Add proxy' }).textContent)
    .toMatch('Every scrape uses this proxy at once. Test it after you save.')
  const url = screen.getByLabelText('Proxy URL')
  expect([url.getAttribute('type'), url.getAttribute('autocapitalize'), url.getAttribute('spellcheck')])
    .toEqual(['url', 'off', 'false'])
  expect(document.getElementById('proxy-url-hint')!.textContent).toBe('Write @ in the user name or password as %40.')
  // The Playground has the same name and the same control type for premium.
  expect(screen.getByRole('checkbox', { name: 'Premium proxy' }).getAttribute('aria-describedby')).toBe('proxy-premium-hint')
  expect(screen.queryByRole('switch')).toBeNull()
  expect(screen.queryByRole('checkbox', { name: 'Enabled' })).toBeNull()
  fireEvent.change(screen.getByLabelText('Label'), { target: { value: 'Home' } })
  fireEvent.change(url, { target: { value: 'http://u:password123@203.0.113.20:3128' } })
  const country = screen.getByLabelText('Country')
  fireEvent.change(country, { target: { value: '1a' } })
  const save = screen.getByRole('button', { name: 'Save' })
  fireEvent.click(save)
  fireEvent.click(save)
  await waitFor(() => expect(country.getAttribute('aria-invalid')).toBe('true'))
  expect(document.activeElement).toBe(country)
  expect(country.parentElement!.textContent).toMatch(`Empty means any country. ${COUNTRY}`)
  expect(fetch).toHaveBeenCalledTimes(2)
  fireEvent.change(country, { target: { value: '' } })
  fireEvent.click(save)
  fireEvent.click(save)
  await screen.findByRole('row', { name: /Home/ })
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(fetch).toHaveBeenCalledTimes(4)
  expect(body(fetch, 2)).toEqual({ label: 'Home', url: 'http://u:password123@203.0.113.20:3128',
    country: null, premium: false })
  expect(screen.getByRole('status').textContent).toBe(`Proxy ${row.label} added.`)
})

test('a session that ends in the add dialog keeps the label and the URL', async () => {
  answers([200, []], [401, { message: 'Log in first.', field: '' }])
  renderPage()
  fireEvent.click(await screen.findByRole('button', { name: 'Add proxy' }))
  fireEvent.change(screen.getByLabelText('Label'), { target: { value: 'Home' } })
  fireEvent.change(screen.getByLabelText('Proxy URL'), { target: { value: 'http://proxy.example.com:8080' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect((await screen.findByRole('alert')).textContent)
    .toBe('Your session ended. Log in again in a new tab, then select Save again.')
  expect([screen.getByLabelText<HTMLInputElement>('Label').value, screen.getByLabelText<HTMLInputElement>('Proxy URL').value])
    .toEqual(['Home', 'http://proxy.example.com:8080'])
})

test('a 400 at the URL shows under it, and edit keeps the stored URL', async () => {
  const fetch = answers([200, [row]], [400, { message: 'The scheme must be http or https.', field: 'url' }],
    [200, row], [200, [row]])
  renderPage()
  fireEvent.click((await screen.findAllByRole('button', { name: `Edit ${row.label}` }))[0]!)
  const url = screen.getByLabelText('Proxy URL')
  fireEvent.change(url, { target: { value: 'ftp://x' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(url.getAttribute('aria-invalid')).toBe('true'))
  expect(screen.getByRole('alert').textContent).toBe('The scheme must be http or https.')
  expect(url.getAttribute('aria-describedby')).toBe(`proxy-url-hint ${screen.getByRole('alert').id}`)
  fireEvent.change(url, { target: { value: '' } })
  expect(screen.getByRole('checkbox', { name: 'Premium proxy' })).toHaveProperty('checked', true)
  expect(screen.getByRole('checkbox', { name: 'Enabled' }).getAttribute('aria-describedby')).toBe('proxy-enabled-hint')
  fireEvent.click(screen.getByRole('checkbox', { name: 'Enabled' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(fetch.mock.calls[2]![1].method).toBe('PUT')
  expect(body(fetch, 2)).toEqual({ label: row.label, url: null, country: 'us', premium: true, enabled: false })
  expect(screen.getByRole('status').textContent).toBe(`Proxy ${row.label} saved.`)
})

test('delete starts on Cancel, shows the URL, sends one request, and moves the focus to the heading', async () => {
  const fetch = answers([200, [row]], [204], [200, []])
  renderPage()
  fireEvent.click((await screen.findAllByRole('button', { name: `Delete ${row.label}` }))[0]!)
  const dialog = screen.getByRole('alertdialog', { name: 'Delete proxy' })
  expect(dialog.textContent).toMatch(`Delete ${row.label}? Requests stop using this proxy at once.`)
  expect(dialog.textContent).toMatch(`Proxy URL: ${row.display}`)
  expect(within(dialog).getByText(row.display).tagName).toBe('CODE')
  expect(document.activeElement).toBe(within(dialog).getByRole('button', { name: 'Cancel' }))
  expect(fetch).toHaveBeenCalledTimes(1)
  const remove = within(dialog).getByRole('button', { name: 'Delete' })
  fireEvent.click(remove)
  fireEvent.click(remove)
  await screen.findByText(/Requests go direct/)
  expect(fetch).toHaveBeenCalledTimes(3)
  expect(fetch.mock.calls[1]).toEqual(['/admin/api/proxies/7', expect.objectContaining({ method: 'DELETE' })])
  expect(screen.getByRole('status').textContent).toBe(`Proxy ${row.label} deleted.`)
  await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('heading', { name: 'Proxies' })))
})

test('a second delete with the same text clears the status first, so it is announced again', async () => {
  const twin = { ...row, id: 9 }
  answers([200, [row, twin]], [204], [200, [twin]], [204], [200, []])
  renderPage()
  const status = screen.getByRole('status')
  for (const proxy of [row, twin]) {
    fireEvent.click((await screen.findAllByRole('button', { name: `Delete ${proxy.label}` }))[0]!)
    expect(status.textContent).toBe('')
    const dialog = screen.getByRole('alertdialog', { name: 'Delete proxy' })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(status.textContent).toBe(`Proxy ${proxy.label} deleted.`))
  }
})

test('loading shows placeholder rows, and a list error has Try again', async () => {
  answers(null, [200, [row]])
  renderPage()
  expect(screen.getByRole('status').textContent).toBe('Loading the proxies…')
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toBe('Cannot load the proxies. Cannot reach the server.')
  expect(screen.getByRole('status').textContent).toBe('')
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await screen.findByRole('row', { name: /Home/ })
  expect(screen.queryByRole('alert')).toBeNull()
})

test('on a phone each proxy is a card: the label is a heading, the values are a list, and the actions have names', async () => {
  answers([200, [{ ...row, enabled: false }]])
  renderPage()
  const card = (await screen.findByRole('heading', { name: row.label, level: 2 })).closest('li')!
  expect(card.closest('ul')!.getAttribute('aria-label')).toBe('Proxies')
  const terms = [...card.querySelectorAll('dt')].map((term) => term.textContent)
  expect(terms).toEqual(['Proxy', 'Country', 'Premium proxy', 'Enabled', 'Last check'])
  expect([...card.querySelectorAll('dd')].map((value) => value.textContent))
    .toEqual([row.display, 'US', 'Yes', 'No', 'Never'])
  expect(within(card).getAllByRole('button').map((button) => button.getAttribute('aria-label')))
    .toEqual(['Test', 'Edit', 'Delete'].map((verb) => `${verb} ${row.label}`))
})

test('a long label wraps, and the proxy URL breaks only after /, : or @, so the port stays whole', async () => {
  const label = 'P'.repeat(100)
  answers([200, [{ ...row, label, display: 'http://demo:***@203.0.113.10:8080' }]])
  renderPage()
  const heading = await screen.findByRole('heading', { name: label, level: 2 })
  expect(heading.className).toContain('wrap-anywhere')
  expect(screen.getByRole('rowheader', { name: label }).className).toContain('wrap-anywhere')
  expect(screen.getByRole('status').className).toContain('wrap-anywhere')
  const parts = (code: Element) => [...code.childNodes].map((node) => node.nodeName === 'WBR' ? '|' : node.textContent).join('')
  const URL = 'http://|demo:|***@|203.0.113.10:|8080'
  for (const code of heading.closest('li')!.querySelectorAll('code')) {
    expect([code.className, parts(code)]).toEqual([expect.not.stringContaining('break-all'), URL])
  }
  fireEvent.click(screen.getAllByRole('button', { name: `Delete ${label}` })[0]!)
  const dialog = screen.getByRole('alertdialog', { name: 'Delete proxy' })
  expect(within(dialog).getByText(`Delete ${label}?`, { exact: false }).className).toContain('wrap-anywhere')
  const code = dialog.querySelector('code')!
  expect([code.className, parts(code)]).toEqual([expect.stringContaining('wrap-break-word'), URL])
})

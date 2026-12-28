import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { answers, renderWithClient } from '../testing'
import { KeysPage } from './KeysPage'

const row = { id: 1, name: 'ci <img src=x onerror=alert(1)>', prefix: 'psk_abcd', monthly_quota: 1000,
  max_concurrency: null, created_at: '2026-12-01T10:00:00Z', revoked_at: null, last_used_at: null, used: 12 }
const KEY = 'psk_abcdefghijklmnopqrstuvwxyz012345'
const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } })
const openCreate = async () => fireEvent.click(await screen.findByRole('button', { name: 'Create key' }))
const escape = () => fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' })
// Hold the next answer until the test releases it. Thus the request is busy for each click
// of the test, also on a slow machine, and the test can see the busy button.
const hold = (fetch: ReturnType<typeof answers>, status: number, body: unknown) => {
  let release = () => { /* The promise sets it at once. */ }
  const answer = new Promise<Response>((done) => {
    release = () => done(new Response(JSON.stringify(body), { status }))
  })
  fetch.mockImplementationOnce(() => answer)
  return release
}

afterEach(() => {
  vi.useRealTimers()
  Reflect.deleteProperty(navigator, 'clipboard')
})

test('the empty state has one Create key button, in the header, like Proxies', async () => {
  answers([200, []])
  renderWithClient(<KeysPage />)
  const card = (await screen.findByText('No API keys yet.')).parentElement!
  expect(screen.getAllByRole('button', { name: 'Create key' })).toHaveLength(1)
  expect(within(card).queryByRole('button')).toBeNull()
})

test('create checks the fields, sends one request, and moves the focus to the field with the error', async () => {
  const fetch = answers([200, []])
  const release = hold(fetch, 422, { message: 'Type a name.', field: 'name' })
  renderWithClient(<KeysPage />)
  await screen.findByText('Create a key to send requests to', { exact: false })
  await openCreate()
  const name = screen.getByLabelText('Name')
  expect(name.getAttribute('maxlength')).toBe('100')
  for (const label of ['Monthly quota', 'Max concurrency']) {
    const input = screen.getByLabelText(label)
    const hint = document.getElementById(input.getAttribute('aria-describedby')!)
    expect(hint?.textContent).toMatch('Leave it empty for no limit.')
  }
  type('Name', 'ci')
  type('Monthly quota', '0')
  const create = screen.getByRole('button', { name: 'Create' })
  fireEvent.click(create)
  expect(screen.getByRole('alert').textContent).toBe('Use a whole number above 0, or leave it empty.')
  expect(document.activeElement).toBe(screen.getByLabelText('Monthly quota'))
  expect(fetch).toHaveBeenCalledTimes(1)
  type('Monthly quota', '')
  type('Name', '   ')
  create.focus()
  fireEvent.click(create)
  fireEvent.click(create)
  await waitFor(() => expect(create.textContent).toBe('Creating…'))
  expect([create.getAttribute('aria-disabled'), document.activeElement]).toEqual(['true', create])
  fireEvent.click(create)
  release()
  await waitFor(() => expect(name.getAttribute('aria-invalid')).toBe('true'))
  expect(document.activeElement).toBe(name)
  expect(name.getAttribute('aria-describedby')).toBe(screen.getByRole('alert').id)
  expect(screen.getByRole('alert').textContent).toBe('Type a name.')
  expect(fetch).toHaveBeenCalledTimes(2)
  expect(JSON.parse(fetch.mock.calls[1]![1].body)).toEqual({ name: '', monthly_quota: null, max_concurrency: null })
})

test('the new key shows one time, selected, Escape keeps it, and the key and the command copy', async () => {
  const fetch = answers([200, []], [201, { ...row, key: KEY }], [200, [row]])
  renderWithClient(<KeysPage />)
  await openCreate()
  type('Name', 'ci')
  fireEvent.click(screen.getByRole('button', { name: 'Create' }))
  const key = (await screen.findByLabelText<HTMLInputElement>('API key'))
  expect(JSON.parse(fetch.mock.calls[1]![1].body)).toEqual({ name: 'ci', monthly_quota: null, max_concurrency: null })
  expect([key.value, key.readOnly, key.selectionStart, key.selectionEnd]).toEqual([KEY, true, 0, KEY.length])
  expect(key.hasAttribute('size')).toBe(false)
  expect(document.activeElement).toBe(key)
  escape()
  expect(screen.getByRole('dialog', { name: 'Your new key' }).textContent).toMatch('Copy this key now. You cannot see it again.')
  const command = `curl '${location.origin}/api/v1/?api_key=${KEY}&url=https://example.com'`
  expect(screen.getByText(/^curl/).textContent).toBe(command)
  expect(screen.getByText('Test it in a terminal')).not.toBeNull()
  const status = within(screen.getByRole('dialog')).getByRole('status')
  fireEvent.click(screen.getByRole('button', { name: 'Copy key' }))
  await waitFor(() => expect(status.textContent).toBe('Copy failed. Select the key and copy it.'))
  fireEvent.click(screen.getByRole('button', { name: 'Copy command' }))
  await waitFor(() => expect(status.textContent).toBe('Copy failed. Select the command and copy it.'))
  expect(document.getSelection()?.toString()).toBe(command)
  const writeText = vi.fn().mockResolvedValue(undefined)
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
  fireEvent.click(screen.getByRole('button', { name: 'Copy key' }))
  await waitFor(() => expect(status.textContent).toBe('Key copied.'))
  fireEvent.click(screen.getByRole('button', { name: 'Copy command' }))
  await waitFor(() => expect(status.textContent).toBe('Command copied.'))
  expect(writeText.mock.calls).toEqual([[KEY], [command]])
  fireEvent.click(screen.getByRole('button', { name: 'Done' }))
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('a session that ends in the create dialog keeps the input, links to the login, and Create works again', async () => {
  const fetch = answers([200, []], [401, { message: 'Log in first.', field: '' }], [201, { ...row, key: KEY }], [200, [row]])
  renderWithClient(<KeysPage />)
  await openCreate()
  type('Name', 'expiry-key')
  type('Monthly quota', '7')
  fireEvent.click(screen.getByRole('button', { name: 'Create' }))
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toBe('Your session ended. Log in again in a new tab, then select Create again.')
  const link = within(alert).getByRole('link', { name: 'Log in again in a new tab' })
  expect([link.getAttribute('href'), link.getAttribute('target'), link.getAttribute('rel')])
    .toEqual(['/login', '_blank', 'noopener'])
  expect(location.pathname).not.toBe('/login')
  expect([screen.getByLabelText<HTMLInputElement>('Name').value, screen.getByLabelText<HTMLInputElement>('Monthly quota').value])
    .toEqual(['expiry-key', '7'])
  fireEvent.click(screen.getByRole('button', { name: 'Create' }))
  await screen.findByLabelText('API key')
  expect(JSON.parse(fetch.mock.calls[2]![1].body)).toEqual({ name: 'expiry-key', monthly_quota: 7, max_concurrency: null })
})

test('the create dialog closes on Escape before the key shows', async () => {
  answers([200, []])
  renderWithClient(<KeysPage />)
  await openCreate()
  escape()
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('the list scrolls in its own box and shows usage, the quota state and the revoked state', async () => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-12-15T12:00:00Z'))
  const full = { ...row, id: 3, name: 'full', monthly_quota: 3, used: 3 }
  const old = { ...row, id: 2, name: 'old', revoked_at: '2026-12-05T10:00:00Z', last_used_at: '2026-12-04T10:00:00Z' }
  answers([200, [row, old, full]])
  renderWithClient(<KeysPage />)
  const oldRow = await screen.findByRole('row', { name: /old/ })
  const region = screen.getByRole('region', { name: 'Keys' })
  expect([region.className, region.getAttribute('tabindex')]).toEqual(['table-scroll', '0'])
  expect(region.querySelector('table')).not.toBeNull()
  expect(oldRow.textContent).toMatch('Revoked')
  expect(within(oldRow).queryByRole('button', { name: /^Revoke/ })).toBeNull()
  expect(oldRow.querySelector('time')?.title).toBe('2026-12-04 10:00:00 UTC')
  expect(document.querySelector('img')).toBeNull()
  const fullRow = screen.getByRole('row', { name: /^full/ })
  expect(fullRow.textContent).toMatch('3 of 3')
  expect(fullRow.textContent).toMatch('Quota reached Resets on 2027-01-01 (UTC).')
  expect(screen.getByRole('row', { name: /^ci/ }).textContent).toMatch('Active')
})

test('revoke needs a confirm, sends one request, announces the result and moves the focus', async () => {
  const fetch = answers([200, [row]], [204])
  const release = hold(fetch, 200, [{ ...row, revoked_at: '2026-12-05T10:00:00Z' }])
  renderWithClient(<main><KeysPage /></main>)
  const table = await screen.findByRole('region', { name: 'Keys' })
  const trigger = within(table).getByRole('button', { name: `Revoke ${row.name}` })
  trigger.focus() // As a real click does. The Dialog returns the focus to its trigger.
  fireEvent.click(trigger)
  const dialog = screen.getByRole('alertdialog', { name: 'Revoke key' })
  expect(dialog.textContent).toMatch(`Revoke ${row.name}? Clients that use this key get 401 at once. You cannot undo this.`)
  expect(document.activeElement).toBe(within(dialog).getByRole('button', { name: 'Cancel' }))
  expect(fetch).toHaveBeenCalledTimes(1)
  const revoke = within(dialog).getByRole('button', { name: 'Revoke key' })
  revoke.focus()
  fireEvent.click(revoke)
  fireEvent.click(revoke)
  await waitFor(() => expect(revoke.textContent).toBe('Revoking…'))
  expect([revoke.getAttribute('aria-disabled'), document.activeElement]).toEqual(['true', revoke])
  fireEvent.click(revoke)
  release()
  // The dialog hides the page from queries by role. It closes after the list refresh.
  await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
  expect(screen.queryByRole('button', { name: /^Revoke/ })).toBeNull()
  expect(screen.getByRole('status').textContent).toBe(`Key ${row.name} revoked.`)
  expect(document.activeElement).toBe(screen.getByRole('heading', { name: 'Keys' }))
  expect(fetch).toHaveBeenCalledTimes(3)
  expect(fetch.mock.calls[1]).toEqual(['/admin/api/keys/1/revoke', expect.objectContaining({ method: 'POST' })])
})

test('Cancel and Escape do not close the dialog while the key is in creation', async () => {
  const fetch = answers([200, []])
  const release = hold(fetch, 201, { ...row, key: KEY })
  renderWithClient(<KeysPage />)
  await openCreate()
  type('Name', 'ci')
  fireEvent.click(screen.getByRole('button', { name: 'Create' }))
  await screen.findByRole('button', { name: 'Creating…' })
  const cancel = screen.getByRole('button', { name: 'Cancel' })
  expect(cancel.getAttribute('aria-disabled')).toBe('true')
  fireEvent.click(cancel)
  escape()
  release()
  expect((await screen.findByLabelText<HTMLInputElement>('API key')).value).toBe(KEY)
})

test('the list shows three skeleton rows while it loads', async () => {
  const fetch = answers()
  const release = hold(fetch, 200, [row])
  renderWithClient(<KeysPage />)
  expect(screen.getByRole('status').textContent).toBe('Loading the keys…')
  expect(document.querySelectorAll('[data-slot="skeleton"]')).toHaveLength(3)
  release()
  await screen.findByRole('region', { name: 'Keys' })
  expect(document.querySelector('[data-slot="skeleton"]')).toBeNull()
  expect(screen.getByRole('status').textContent).toBe('')
})

test('a list error shows the message, and Try again loads the list again', async () => {
  const fetch = answers([500, { message: 'The database is busy.' }], [200, [row]])
  renderWithClient(<KeysPage />)
  expect((await screen.findByRole('alert')).textContent).toBe('Cannot load the keys. The database is busy.')
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await screen.findByRole('region', { name: 'Keys' })
  expect(screen.queryByRole('alert')).toBeNull()
  expect(fetch).toHaveBeenCalledTimes(2)
})

test('on a phone each key is a card: the name is a heading, and the values are a list of terms', async () => {
  answers([200, [row, { ...row, id: 2, name: 'old', revoked_at: '2026-12-05T10:00:00Z' }]])
  renderWithClient(<KeysPage />)
  const cards = within(await screen.findByRole('list', { name: 'Keys' })).getAllByRole('listitem')
  expect(cards.map((card) => within(card).getByRole('heading', { level: 2 }).textContent)).toEqual([row.name, 'old'])
  const terms = [...cards[0]!.querySelectorAll('dt')].map((term) => term.textContent)
  expect(terms).toEqual(['Prefix', 'Used this month', 'Concurrency', 'Last used', 'State'])
  expect([...cards[0]!.querySelectorAll('dd')].map((value) => value.textContent)).toEqual(
    ['psk_abcd…', '12 of 1,000', 'No limit', 'Never', 'Active'])
  expect(within(cards[0]!).getByRole('button', { name: `Revoke ${row.name}` })).toBeTruthy()
  expect(within(cards[1]!).queryByRole('button')).toBeNull()
})

test('a long name wraps in its card, its dialog and the table, and a prefix or a time stays on one line', async () => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-12-15T12:00:00Z'))
  const name = `qa-key-${'x'.repeat(80)}`
  const long = { ...row, name, last_used_at: '2026-12-04T10:00:00Z' }
  const old = { ...row, id: 2, name: 'old', revoked_at: '2026-12-05T10:00:00Z' }
  answers([200, [long, old, { ...row, id: 3, name: 'full', monthly_quota: 3, used: 3 }]])
  renderWithClient(<KeysPage />)
  const card = (await screen.findByRole('heading', { name, level: 2 })).closest('li')!
  expect(within(card).getByRole('heading').className).toContain('wrap-anywhere')
  expect(screen.getByRole('rowheader', { name }).className).toContain('wrap-anywhere')
  for (const prefix of screen.getAllByText('psk_abcd…')) expect(prefix.className).toContain('whitespace-nowrap')
  for (const time of document.querySelectorAll('time')) expect(time.parentElement!.className).toContain('whitespace-nowrap')
  // The badge and its text are one flex row with an 8 px gap, on one baseline.
  for (const badge of document.querySelectorAll('[data-slot=badge]')) {
    if (badge.textContent !== 'Active') expect(badge.parentElement!.className).toMatch(/flex .*items-baseline gap-x-2/)
  }
  expect(screen.getByRole('status').className).toContain('wrap-anywhere')
  fireEvent.click(within(card).getByRole('button', { name: `Revoke ${name}` }))
  const dialog = screen.getByRole('alertdialog', { name: 'Revoke key' })
  expect(within(dialog).getByText(`Revoke ${name}?`, { exact: false }).className).toContain('wrap-anywhere')
})

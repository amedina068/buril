import { focusManager } from '@tanstack/react-query'
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import { App } from './App'
import { PRODUCT_NAME } from './brand'
import { answers, renderWithClient } from './testing'

beforeEach(() => history.replaceState(null, '', '/keys'))

test('the boot gate routes to setup while no owner exists', async () => {
  answers([200, { needs_setup: true }], [200, { needs_setup: true, token_ok: true }])
  renderWithClient(<App />)
  expect(await screen.findByRole('heading', { name: `Set up ${PRODUCT_NAME}` })).toBeTruthy()
  await waitFor(() => expect(location.pathname).toBe('/setup'))
})

const READY = [200, { needs_setup: false }] as [number, unknown]
const NO_SESSION = [401, { message: 'Log in first.', field: '' }] as [number, unknown]

test('the shell marks the current page and follows the nav links', async () => {
  answers(READY, [204])
  renderWithClient(<App />)
  const keys = await screen.findByRole('link', { name: 'Keys' })
  expect(keys.getAttribute('aria-current')).toBe('page')
  fireEvent.click(screen.getByRole('link', { name: 'Log' }))
  expect(await screen.findByRole('heading', { name: 'Log' })).toBeTruthy()
  expect(location.pathname).toBe('/log')
  expect(keys.getAttribute('aria-current')).toBeNull()
  expect(document.title).toBe(`Log · ${PRODUCT_NAME}`)
  expect(document.activeElement).toBe(screen.getByRole('heading', { name: 'Log' }))
})

test('a visitor without a session goes to the login page', async () => {
  // The 401 clears the cache, so setup-status loads again.
  answers(READY, NO_SESSION, READY, NO_SESSION)
  renderWithClient(<App />)
  expect(await screen.findByRole('heading', { name: `Log in to ${PRODUCT_NAME}` })).toBeTruthy()
  expect(location.pathname + location.search).toBe('/login?next=%2Fkeys')
  expect(screen.queryByRole('link', { name: 'Keys' })).toBeNull()
})

test('a failed background refetch of setup-status keeps the shell', async () => {
  answers(READY, [204], null)
  const { client } = renderWithClient(<App />)
  await screen.findByRole('link', { name: 'Keys' })
  await act(async () => {
    await client.refetchQueries({ queryKey: ['setup-status'] })
    // TanStack Query tells the observers in a setTimeout batch.
    await new Promise((resolve) => setTimeout(resolve, 0))
  })
  expect(screen.getByRole('link', { name: 'Keys' })).toBeTruthy()
})

test('a session that ends while the tab is hidden keeps the open dialog and says so in one line', async () => {
  answers(READY, [204], [200, []], NO_SESSION, NO_SESSION, [204], [200, []])
  renderWithClient(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Create key' }))
  fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'kept-key' } })
  // The tab comes back: the session probe and the key list refetch and get 401.
  const refocus = () => act(async () => {
    focusManager.setFocused(false)
    focusManager.setFocused(true)
    await new Promise((resolve) => setTimeout(resolve, 10))
  })
  await refocus()
  const line = 'Your session ended. Log in again in a new tab.'
  expect(screen.getAllByText((_, node) => node?.textContent === line && node.tagName === 'P')).toHaveLength(1)
  const link = screen.getByRole('link', { name: 'Log in again in a new tab', hidden: true })
  expect([link.getAttribute('href'), link.getAttribute('target')]).toEqual(['/login', '_blank'])
  expect(location.pathname).toBe('/keys')
  expect(screen.getByLabelText<HTMLInputElement>('Name').value).toBe('kept-key')
  expect(screen.queryByText(/Cannot load the keys/)).toBeNull()
  // After a login in the other tab, the next refetch works and the line goes away.
  await refocus()
  expect(screen.queryByText(line)).toBeNull()
  focusManager.setFocused(undefined)
})

test('a slow boot shows Loading after 300 ms only, so a fast boot does not blink', async () => {
  vi.stubGlobal('fetch', vi.fn(() => new Promise(() => { /* The server does not answer. */ })))
  renderWithClient(<App />)
  expect(screen.queryByRole('status')).toBeNull()
  await new Promise((resolve) => setTimeout(resolve, 200))
  expect(screen.queryByRole('status')).toBeNull()
  expect((await screen.findByRole('status')).textContent).toBe('Loading…')
})

test('a network failure shows a retry button', async () => {
  answers(null, READY, [204])
  renderWithClient(<App />)
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toBe('Cannot reach the server.')
  expect(alert.closest('[data-slot="alert"]')?.querySelector('svg')?.getAttribute('aria-hidden')).toBe('true')
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByRole('heading', { name: 'Keys' })).toBeTruthy()
})

test('logout clears the query cache and goes to the login page', async () => {
  answers(READY, [204], [200, []], [204], READY, NO_SESSION)
  const { client } = renderWithClient(<App />)
  client.setQueryData(['keys'], [])
  fireEvent.click(await screen.findByRole('button', { name: 'Log out' }))
  expect(await screen.findByRole('heading', { name: `Log in to ${PRODUCT_NAME}` })).toBeTruthy()
  expect(client.getQueryData(['keys'])).toBeUndefined()
})

test('a logged-in owner who opens the login page goes to Keys', async () => {
  history.replaceState(null, '', '/login?next=%2Flogin')
  answers(READY, [204], [200, []])
  renderWithClient(<App />)
  expect(await screen.findByRole('heading', { name: 'Keys' })).toBeTruthy()
  expect(location.pathname + location.search).toBe('/keys')
})

test('Not found has a link to Keys', async () => {
  history.replaceState(null, '', '/nothing')
  answers(READY, [204])
  renderWithClient(<App />)
  const main = (await screen.findByRole('heading', { name: 'Page not found' })).closest('main')!
  fireEvent.click(within(main).getByRole('link', { name: 'Keys' }))
  expect(await screen.findByRole('heading', { name: 'Keys' })).toBeTruthy()
})

test('the theme group sets the theme and keeps it', async () => {
  answers(READY, [204], [200, []])
  renderWithClient(<App />)
  fireEvent.click(await screen.findByRole('radio', { name: 'Dark' }))
  expect(document.documentElement.dataset['theme']).toBe('dark')
  expect(localStorage.getItem('theme')).toBe('dark')
  fireEvent.click(screen.getByRole('radio', { name: 'System' }))
  expect(document.documentElement.dataset['theme']).toBeUndefined()
  expect(localStorage.getItem('theme')).toBeNull()
})

test('the skip link is the first focus stop and moves the focus to the page heading', async () => {
  answers(READY, [204], [200, []])
  renderWithClient(<App />)
  const heading = await screen.findByRole('heading', { name: 'Keys' })
  const skip = screen.getByRole('link', { name: 'Skip to main content' })
  expect(document.querySelector('a[href], button, input')).toBe(skip)
  expect(skip.getAttribute('href')).toBe('#main')
  expect(document.getElementById('main')?.tagName).toBe('MAIN')
  skip.focus()
  fireEvent.click(skip)
  expect(document.activeElement).toBe(heading)
  expect(location.hash).toBe('')
})

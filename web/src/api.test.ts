import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ApiError, login, logout, queryClient, request, SESSION_ENDED, setupStatus } from './api'
import { answers } from './testing'
import { safeNext } from './useRoute'

beforeEach(() => history.replaceState(null, '', '/keys?page=2'))

const NO_SESSION = [401, { message: 'Log in first.', field: '' }] as [number, unknown]
// A list query as a page loads it. With staleTime 0, a query that has data refetches.
const load = () => queryClient.query({ queryKey: ['keys'], queryFn: () => request('/keys'), staleTime: 0 })

test('a private 401 of a first load goes to the login page with the path as next', async () => {
  const fetch = answers(NO_SESSION, NO_SESSION)
  const length = history.length
  queryClient.setQueryData(['proxies'], ['cached proxy'])
  await expect(load()).rejects.toEqual(new ApiError(401, 'Log in first.', '', true))
  expect(queryClient.getQueryData(['proxies'])).toBeUndefined()
  expect(location.pathname + location.search).toBe('/login?next=%2Fkeys%3Fpage%3D2')
  expect(history.length).toBe(length)
  // A second 401 on the login page keeps its next path.
  await expect(load()).rejects.toMatchObject({ status: 401 })
  expect(location.pathname + location.search).toBe('/login?next=%2Fkeys%3Fpage%3D2')
  const init = expect.objectContaining({ credentials: 'same-origin' })
  expect(fetch).toHaveBeenCalledWith('/admin/api/keys', init)
})

test('a 401 in a known session says that the session ended', async () => {
  answers(NO_SESSION)
  queryClient.setQueryData(['session'], true)
  await expect(load()).rejects.toMatchObject({ status: 401 })
  expect(location.pathname + location.search).toBe('/login?next=%2Fkeys%3Fpage%3D2&reason=expired')
})

test('a 401 of a refetch keeps the page and its data until a request works again', async () => {
  answers(NO_SESSION, [200, ['new key']])
  queryClient.setQueryData(['session'], true)
  queryClient.setQueryData(['keys'], ['cached key'])
  await expect(load()).rejects.toMatchObject({ status: 401 })
  expect(location.pathname + location.search).toBe('/keys?page=2')
  expect(queryClient.getQueryData(['keys'])).toEqual(['cached key'])
  expect(queryClient.getQueryData(SESSION_ENDED)).toBe(true)
  await load()
  expect(queryClient.getQueryData(SESSION_ENDED)).toBe(false)
})

test.each(['POST', 'PUT', 'PATCH', 'DELETE'])('a %s 401 keeps the page and its data, so a form keeps its values', async (method) => {
  answers([401, { message: 'Log in first.', field: '' }])
  queryClient.setQueryData(['session'], true)
  queryClient.setQueryData(['keys'], ['cached key'])
  await expect(request('/keys', { method })).rejects.toMatchObject({ status: 401 })
  expect(location.pathname + location.search).toBe('/keys?page=2')
  expect(queryClient.getQueryData(['keys'])).toEqual(['cached key'])
})

test('a 401 from Log out still goes to the login page', async () => {
  answers([401, { message: 'Log in first.', field: '' }])
  await expect(logout()).rejects.toMatchObject({ status: 401 })
  expect(location.pathname).toBe('/login')
})

test('a login 401 shows its message and does not redirect', async () => {
  answers([401, { message: 'Wrong password.', field: 'password' }])
  const error = { status: 401, message: 'Wrong password.', field: 'password' }
  await expect(login('x')).rejects.toMatchObject(error)
  expect(location.pathname).toBe('/keys')
})

test('a network failure is an ApiError with status 0', async () => {
  answers(null)
  await expect(request('/keys')).rejects.toEqual(new ApiError(0, 'Cannot reach the server.'))
})

test('a 200 that is not JSON is an ApiError', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(new Response('<html>', { status: 200 })))
  await expect(request('/keys')).rejects.toEqual(new ApiError(200, 'The server answer is not valid JSON.'))
})

test.each([null, 'Bad Gateway', { message: 5, field: [] }])('a 502 with the body %j is an ApiError', async (body) => {
  answers([502, body])
  await expect(request('/keys')).rejects.toEqual(new ApiError(502, 'The server answered 502.'))
})

test.each([
  ['/log?x=1', '/log?x=1'],
  ['//evil.example', '/keys'],
  ['/\t/evil.example', '/keys'],
  ['/\\evil.example', '/keys'],
  ['https://evil.example/', '/keys'],
  ['/.//evil.example', '/keys'],
  ['//[', '/keys'],
])('safeNext(%j) is %j', (next, path) => {
  expect(safeNext(next)).toBe(path)
})

// In jsdom, URL inherits parse. An own undefined property hides it, and the delete shows it again.
afterEach(() => Reflect.deleteProperty(URL, 'parse'))

test('safeNext works in a browser without URL.parse', () => {
  Object.defineProperty(URL, 'parse', { value: undefined, configurable: true })
  expect(safeNext('/log?x=1')).toBe('/log?x=1')
  expect(safeNext('//[')).toBe('/keys')
})

test('the setup status sends the token of the link', async () => {
  const fetch = answers([200, { needs_setup: true, token_ok: true }], [200, { needs_setup: true }])
  await setupStatus('a b')
  await setupStatus()
  expect(fetch.mock.calls.map((call) => call[0])).toEqual([
    '/admin/api/setup/status?token=a%20b',
    '/admin/api/setup/status',
  ])
})

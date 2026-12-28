import { QueryCache, QueryClient, type Query } from '@tanstack/react-query'
import type { SetupStatus } from './api-types'
import { navigate } from './useRoute'

// The one query client. No automatic retry: a 401 must not repeat, and the boot page
// has a Retry button.
export const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError: queryFailed }),
  defaultOptions: { queries: { retry: false } },
})

/** True after a refetch got 401. The shell then says that the session ended. */
export const SESSION_ENDED = ['session-ended']

/**
 * The one error shape of the admin API. Status 0 means that the server did not answer.
 * ended is true for a 401 that means that the session ended.
 */
export class ApiError extends Error {
  constructor(readonly status: number, message: string, readonly field = '', readonly ended = false) {
    super(message)
  }
}

type Options = { method?: string; body?: unknown; redirect?: boolean }

/**
 * Call the admin API. With redirect, a 401 means that the session ended. Only a read has redirect
 * by default. A write keeps the page, so that a form keeps its values for a second try.
 */
export async function request<T = void>(
  path: string,
  { method = 'GET', body, redirect = method === 'GET' }: Options = {},
): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/admin/api${path}`, {
      method,
      credentials: 'same-origin',
      ...(body !== undefined && { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
    })
  } catch {
    throw new ApiError(0, 'Cannot reach the server.')
  }
  const ended = response.status === 401 && redirect
  // A read is a query. The query cache decides if the page stays.
  if (ended && method !== 'GET') toLogin()
  if (response.ok && queryClient.getQueryData(SESSION_ENDED)) queryClient.setQueryData(SESSION_ENDED, false)
  if (!response.ok) {
    const error: unknown = await response.json().catch(() => null)
    const message = text(error, 'message') ?? `The server answered ${response.status}.`
    throw new ApiError(response.status, message, text(error, 'field') ?? '', ended)
  }
  if (response.status === 204) return undefined as T
  const data: unknown = await response.json().catch(() => {
    throw new ApiError(response.status, 'The server answer is not valid JSON.')
  })
  return data as T
}

/**
 * A 401 of a first load goes to the login page. A 401 of a refetch keeps the page and its data,
 * for example an open dialog. Then the shell says that the session ended.
 */
function queryFailed(error: Error, query: Query<unknown, unknown, unknown>) {
  if (!(error instanceof ApiError && error.ended)) return
  if (query.state.data === undefined) toLogin()
  else queryClient.setQueryData(SESSION_ENDED, true)
}

function toLogin() {
  if (location.pathname === '/login') return
  // A 401 after a good session probe means that the session ended, so the login page says so.
  const reason = queryClient.getQueryData(['session']) === true ? '&reason=expired' : ''
  queryClient.clear() // No data of the ended session stays readable, for example after Back.
  const next = encodeURIComponent(location.pathname + location.search)
  navigate(`/login?next=${next}${reason}`, true)
}

/** A string field of an error body, which can be any JSON or no JSON. */
function text(body: unknown, name: 'message' | 'field'): string | undefined {
  const value: unknown = typeof body === 'object' && body !== null ? Reflect.get(body, name) : undefined
  return typeof value === 'string' ? value : undefined
}

// The setup and login calls show their own 401 and 403, so they do not redirect.
// With a token, the answer also says if the setup form can use it, and why not.
export const setupStatus = (token?: string) =>
  request<SetupStatus>(
    token === undefined ? '/setup/status' : `/setup/status?token=${encodeURIComponent(token)}`,
    { redirect: false },
  )
export const setup = (token: string, password: string) =>
  request('/setup', { method: 'POST', body: { token, password }, redirect: false })
export const login = (password: string) =>
  request('/login', { method: 'POST', body: { password }, redirect: false })
export const logout = () => request('/logout', { method: 'POST', redirect: true })
// A query result must not be undefined, so the probe answers true.
export const checkSession = () => request('/session').then(() => true)

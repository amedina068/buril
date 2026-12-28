import { useQuery, useQueryClient } from '@tanstack/react-query'
import { FlaskConical, Globe, KeyRound, LogOut, ScrollText } from 'lucide-react'
import { lazy, Suspense, useEffect, useState, type MouseEvent } from 'react'
import { checkSession, logout, SESSION_ENDED, setupStatus } from './api'
import { SessionEnded } from './components/ErrorText'
import { PRODUCT_NAME } from './brand'
import { PageHeader } from './components/PageHeader'
import { ListError, StatusLine } from './components/States'
import { Button } from './components/ui/button'
import { Wordmark } from './components/Wordmark'
import { LoginPage, loginNext } from './pages/LoginPage'
import { SetupPage } from './pages/SetupPage'
import { readTheme, saveTheme, type Theme } from './theme'
import { focusHeading, navigate, useRoute } from './useRoute'

// Each page is a lazy chunk. Thus the login path does not load the page code and the dialogs.
const KeysPage = lazy(() => import('./pages/KeysPage').then((page) => ({ default: page.KeysPage })))
const ProxiesPage = lazy(() => import('./pages/ProxiesPage').then((page) => ({ default: page.ProxiesPage })))
const PlaygroundPage = lazy(() => import('./pages/PlaygroundPage').then((page) => ({ default: page.PlaygroundPage })))
const LogPage = lazy(() => import('./pages/LogPage').then((page) => ({ default: page.LogPage })))

// The route table of the shell. Each page has its own file.
const pages = [
  { path: '/keys', label: 'Keys', Icon: KeyRound, Page: KeysPage },
  { path: '/playground', label: 'Playground', Icon: FlaskConical, Page: PlaygroundPage },
  { path: '/proxies', label: 'Proxies', Icon: Globe, Page: ProxiesPage },
  { path: '/log', label: 'Log', Icon: ScrollText, Page: LogPage },
]

export function App() {
  const path = useRoute()
  // The owner does not go away while the app runs, so setup-status needs no refetch.
  const status = useQuery({
    queryKey: ['setup-status'],
    queryFn: () => setupStatus(),
    staleTime: Infinity,
  })
  const needsSetup = status.data?.needs_setup
  // After setup, the probe sends a visitor without a session to the login page. On the login
  // page, a good session goes on to the next page.
  const session = useQuery({ queryKey: ['session'], queryFn: checkSession, enabled: needsSetup === false })
  const target = needsSetup ? '/setup'
    : ['/', '/setup'].includes(path) ? '/keys'
    : path === '/login' && session.data ? loginNext()
    : path
  useEffect(() => {
    if (needsSetup !== undefined && target !== path) navigate(target, true)
  }, [needsSetup, target, path])
  const page = pages.find((page) => page.path === path)
  const title = needsSetup ? 'Set up' : path === '/login' ? 'Log in' : (page?.label ?? 'Not found')
  useEffect(() => {
    document.title = `${title} · ${PRODUCT_NAME}`
  }, [title])

  // A failed refetch keeps the old data. Then the page stays, and no Retry page replaces it.
  if (status.data === undefined) return <Boot query={status} />
  if (needsSetup) return <SetupPage />
  if (path === '/login') return session.isPending ? <Boot query={session} /> : <LoginPage />
  if (session.data === undefined) return <Boot query={session} />
  return <Shell path={path} />
}

function Boot({ query }: { query: { error: Error | null; refetch: () => unknown } }) {
  // A fast start shows no text, so the screen does not blink.
  const [late, setLate] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setLate(true), 300)
    return () => clearTimeout(timer)
  }, [])
  return (
    <div className="grid min-h-dvh place-content-center justify-items-center gap-4 p-4">
      <Wordmark />
      <ListError query={query} />
      {!query.error && late && <StatusLine>Loading…</StatusLine>}
    </div>
  )
}

// Below 640 px the nav is a tab bar at the bottom of the screen. It is the same element.
const NAV = 'fixed inset-x-0 bottom-0 z-10 grid grid-cols-4 border-t bg-background pb-[env(safe-area-inset-bottom)] sm:static sm:flex sm:self-stretch sm:border-0 sm:bg-transparent sm:p-0'
const TAB = 'relative flex h-14 flex-col items-center justify-center gap-1 text-xs font-medium text-muted-foreground transition-colors duration-120 hover:text-foreground aria-[current=page]:text-foreground sm:h-auto sm:flex-row sm:gap-2 sm:px-3 sm:text-sm after:absolute after:inset-x-3 after:top-0 after:h-0.5 aria-[current=page]:after:bg-gold-ink sm:after:top-auto sm:after:bottom-0'
const FRAME = 'mx-auto w-full max-w-6xl px-4 sm:px-6'
// The skip link shows only while it has the focus. It is the first focus stop of the page.
const SKIP = 'sr-only z-20 rounded-md border bg-background px-3 py-2 text-sm font-medium focus:not-sr-only focus:fixed focus:start-4 focus:top-2'

/** Move the focus to the page heading. The URL keeps no hash, so the route stays the same. */
function skip(event: MouseEvent<HTMLAnchorElement>) {
  event.preventDefault()
  focusHeading()
}

function Shell({ path }: { path: string }) {
  const client = useQueryClient()
  const [error, setError] = useState('')
  // A refetch that got 401 sets this. The page keeps its state, for example an open dialog.
  const ended = useQuery({ queryKey: SESSION_ENDED, queryFn: () => false, initialData: false, staleTime: Infinity }).data
  const page = pages.find((page) => page.path === path)
  // Clear the cache, so that no data of the session stays readable after logout.
  const logOut = () =>
    logout().then(() => {
      client.clear()
      navigate('/login')
    }, (e: Error) => setError(e.message))
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className={SKIP} onClick={skip}>Skip to main content</a>
      <header className="sticky top-0 z-10 border-b bg-background">
        <div className={`${FRAME} flex h-14 items-center gap-6`}>
          <Wordmark />
          <nav aria-label="Main" className={NAV}>
            {pages.map(({ path: href, label, Icon }) => (
              <a key={href} href={href} className={TAB} onClick={follow}
                aria-current={href === path ? 'page' : undefined}>
                <Icon aria-hidden="true" className="size-5 sm:size-4" />
                {label}
              </a>
            ))}
          </nav>
          {/* Below 768 px, the button shows only its icon, so the header fits at 640 px (200 percent zoom). */}
          <Button variant="ghost" className="ms-auto -me-2 text-muted-foreground hover:text-foreground max-md:w-11 max-md:px-0" onClick={logOut}>
            <LogOut aria-hidden="true" />
            <span className="max-md:sr-only">Log out</span>
          </Button>
        </div>
        {error && <p role="alert" className={`${FRAME} my-4 text-garnet`}>{error}</p>}
        {ended && <StatusLine tone="error" className={`${FRAME} my-4`}><SessionEnded /></StatusLine>}
      </header>
      <main id="main" className={`${FRAME} flex-1 pt-10 pb-16`}>
        <Suspense>
          {page ? <page.Page /> : (
            <PageHeader title="Page not found" subtitle={<>This page does not exist. Go to <a href="/keys"
              className="underline underline-offset-2" onClick={follow}>Keys</a>.</>} />
          )}
          <FocusHeading key={path} />
        </Suspense>
      </main>
      <footer className="mb-[calc(3.5rem+env(safe-area-inset-bottom))] border-t sm:mb-0">
        <div className={`${FRAME} flex flex-wrap items-center justify-between gap-4 py-4 text-sm text-muted-foreground`}>
          <span>{`${PRODUCT_NAME} ${__APP_VERSION__}`.trim()}</span>
          <ThemeGroup />
        </div>
      </footer>
    </div>
  )
}

/** Focus the h1 of a new page. In a Suspense boundary, this runs after the page chunk loads. */
function FocusHeading() {
  useEffect(focusHeading, [])
  return null
}

const THEMES: [Theme, string][] = [['system', 'System'], ['light', 'Light'], ['dark', 'Dark']]

/** Native radio inputs as a segmented control: no JS package and no popover. */
function ThemeGroup() {
  const [theme, setTheme] = useState(readTheme)
  return (
    <fieldset className="flex items-center gap-3">
      <legend className="float-left">Theme</legend>
      <span className="inline-flex rounded-full border bg-background p-0.5">
        {THEMES.map(([value, label]) => (
          <label key={value} className="cursor-pointer rounded-full px-3 py-1 transition-colors duration-120 hover:text-foreground has-checked:bg-muted has-checked:text-foreground has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring forced-colors:has-checked:underline pointer-coarse:py-3">
            <input type="radio" name="theme" className="sr-only" checked={theme === value}
              onChange={() => {
                setTheme(value)
                saveTheme(value)
              }} />
            {label}
          </label>
        ))}
      </span>
    </fieldset>
  )
}

function follow(event: MouseEvent<HTMLAnchorElement>) {
  // A middle click or Ctrl+click opens a new tab as usual.
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) return
  event.preventDefault()
  navigate(event.currentTarget.pathname)
}

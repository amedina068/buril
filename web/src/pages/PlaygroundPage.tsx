import { useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { ChevronRight } from 'lucide-react'
import { Fragment, useEffect, useRef, useState, type SubmitEvent } from 'react'
import { cn } from '@/lib/utils'
import { request, type ApiError } from '../api'
import type { PlaygroundResult as Result } from '../api-types'
import { ErrorText } from '../components/ErrorText'
import { PageHeader } from '../components/PageHeader'
import { StatusLine } from '../components/States'
import { Button } from '../components/ui/button'
import { Checkbox } from '../components/ui/checkbox'
import { Field, FieldDescription, FieldError } from '../components/ui/field'
import { Input } from '../components/ui/input'
import { Label } from '../components/ui/label'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/ui/tabs'
import { Textarea } from '../components/ui/textarea'

type Params = Record<string, string | boolean>
/**
 * The last run. It is in the query client and not in the page, so a return to the page shows it
 * and blocks a second run. A logout clears the client, and with it the run.
 */
type Run = { id: number; params: Params; started: number; result?: Result; error?: ApiError }
const KEY = ['playground']
let runs = 0

// The URL field shows at all times. The other fields are in More options.
const TEXT = [
  ['wait', 'Wait (ms)', 'The time to wait after the page loads. Only with Render JavaScript.', 'numeric'],
  ['wait_for', 'Wait for (CSS selector)', 'Wait until the page has this element, for example #content. ' +
    'Only with Render JavaScript.', 'text'],
  ['timeout', 'Timeout (ms)', 'The time limit of the scrape. A value below 1000 uses the default.', 'numeric'],
  ['country_code', 'Country code', 'Two letters, for example us. The scrape uses a proxy of this country.', 'text'],
] as const
const FLAGS = [['render_js', 'Render JavaScript', true, 'Run the page in a browser.'],
  ['block_resources', 'Block images and fonts', true, 'The browser does not load them, so the page loads faster.'],
  ['premium_proxy', 'Premium proxy', false, 'Use only the premium proxies of the pool.']] as const
const RULES_ERROR = 'Extract rules (JSON) is not valid JSON. Put each name and text in double quotes, ' +
  'for example {"title": "h1"}.'
const PHRASES: Record<number, string> = { 200: 'OK', 201: 'Created', 204: 'No Content', 301: 'Moved Permanently',
  302: 'Found', 304: 'Not Modified', 400: 'Bad Request', 401: 'Unauthorized', 403: 'Forbidden', 404: 'Not Found',
  429: 'Too Many Requests', 500: 'Internal Server Error', 502: 'Bad Gateway', 503: 'Service Unavailable',
  504: 'Gateway Timeout' }
// A phone keyboard can type curly quotes. JSON and CSS need straight quotes.
const STRAIGHT: Record<string, string> = { '“': '"', '”': '"', '‘': "'", '’': "'" }
const straight = (text: string) => text.replace(/[“”‘’]/g, (quote) => STRAIGHT[quote] ?? quote)
// The off values stop a phone from changing the text.
const PLAIN = { autoCapitalize: 'off', autoCorrect: 'off', autoComplete: 'off', spellCheck: false }
// A panel is focusable, so a keyboard user can scroll a long body.
const PANEL = 'max-h-[30rem] overflow-auto p-4 font-mono text-[13px] leading-5'
const TONE = ['text-jade', 'text-jade', 'text-amber', 'text-garnet', 'text-garnet']

/**
 * The same request as a curl command for /api/v1, with a placeholder for the key. Each param is on its own
 * line, so a line cannot break inside a flag.
 */
function curl(params: Params) {
  const quote = (text: string) => `'${text.replaceAll("'", `'\\''`)}'`
  const pairs = Object.entries({ api_key: 'YOUR_API_KEY', ...params })
  return [`curl -G ${quote(`${location.origin}/api/v1/`)}`,
    ...pairs.map(([name, value]) => `  --data-urlencode ${quote(`${name}=${value}`)}`)].join(' \\\n')
}

/** A duration of 1000 ms or more is easier to read in seconds, for example "11.3 s". */
const duration = (ms: number) => (ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`)

const running = (run: Run | null | undefined) => !!run && !run.result && !run.error

/** Start a run, if no run is in progress. The answer of a run that a logout cleared is dropped. */
function start(client: QueryClient, params: Params) {
  if (running(client.getQueryData<Run>(KEY))) return
  const run: Run = { id: ++runs, params, started: Date.now() }
  client.setQueryData(KEY, run)
  // Compare the id, not the object. setQueryData can keep a copy of the run and not the run itself.
  const end = (change: Partial<Run>) => {
    if (client.getQueryData<Run>(KEY)?.id === run.id) client.setQueryData(KEY, { ...run, ...change })
  }
  request<Result>('/playground', { method: 'POST', body: params })
    .then((result) => end({ result }), (error: ApiError) => end({ error }))
    // A run writes a log row, so the Log page must not show its cached rows.
    .finally(() => client.invalidateQueries({ queryKey: ['log'] }))
}

/** The seconds since the start, in steps of 10, so that a screen reader is not interrupted each second. */
function useSeconds(started: number | undefined) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    if (started === undefined) return
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [started])
  return started === undefined ? 0 : Math.max(0, Math.floor((now - started) / 10000) * 10)
}

/** The status line. An error status gives the reason from the buril error body. */
function statusText(run: Run | null | undefined, seconds: number) {
  if (!run) return 'Run a request to see the status, the headers and the body here.'
  if (run.error) return <ErrorText error={run.error} action="Run" />
  if (!run.result) return seconds ? `Running… ${seconds} s` : 'Running…'
  const { status, duration_ms, body, headers } = run.result
  const cost = headers['spb-cost'] === undefined ? '' : `, cost ${headers['spb-cost']}`
  let reason = ''
  try {
    const error = status >= 400 ? (JSON.parse(body) as { message?: unknown } | null) : null
    const message = error?.message
    if (typeof message === 'string') reason = `: ${message}`
  } catch { /* The body is not a buril error. */ }
  // The badge has the number and the phrase, so the state is not only a color.
  return (
    <>
      <span className={cn('inline-flex items-center gap-1.5 rounded-full border border-current/40 px-2 font-medium',
        TONE[Math.floor(status / 100) - 1] ?? 'text-garnet')}>
        <span aria-hidden="true" className="size-1.5 rounded-full bg-current" />
        {`${status} ${PHRASES[status] ?? ''}`.trim()}
      </span>
      {` in ${duration(duration_ms)}${cost}${reason}`}
    </>
  )
}

export function PlaygroundPage() {
  const client = useQueryClient()
  const run = useQuery<Run | null>({ queryKey: KEY, queryFn: () => null, enabled: false,
    staleTime: Infinity, gcTime: Infinity }).data
  const busy = running(run)
  const seconds = useSeconds(busy ? run?.started : undefined)
  const [rulesBad, setRulesBad] = useState(false)
  const rules = useRef<HTMLTextAreaElement>(null)
  const more = useRef<HTMLDetailsElement>(null)
  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = event.currentTarget.elements
    const field = (name: string) => form.namedItem(name) as HTMLInputElement
    // The fields show the text that the request sends.
    for (const name of ['wait_for', 'extract_rules']) field(name).value = straight(field(name).value)
    const url = field('url').value.trim()
    if (url && !/^[a-z][a-z0-9+.-]*:\/\//i.test(url)) field('url').value = `https://${url}`
    try {
      if (field('extract_rules').value.trim()) JSON.parse(field('extract_rules').value)
      setRulesBad(false)
    } catch {
      setRulesBad(true)
      if (more.current) more.current.open = true
      rules.current?.focus()
      return
    }
    const data = new FormData(event.currentTarget)
    const params: Params = {}
    for (const [name, value] of data) if (typeof value === 'string' && value.trim()) params[name] = value.trim()
    for (const [name] of FLAGS) params[name] = data.has(name)
    start(client, params)
  }
  const before = (name: string) => {
    const value = run?.params[name]
    return typeof value === 'string' ? value : undefined
  }
  // More options opens by itself when a field in it has a value of the last run.
  const [moreOpen] = useState(() => [...TEXT.map(([name]) => name), 'extract_rules'].some((name) => before(name)))
  const result = run?.result
  const field = (name: string) => ({ id: `play-${name}`, name, defaultValue: before(name),
    'aria-describedby': `play-${name}-hint`, ...PLAIN })
  const hint = (name: string, text: string) => <FieldDescription id={`play-${name}-hint`}>{text}</FieldDescription>
  return (
    <>
      <PageHeader title="Playground" subtitle="Run one scrape with no API key. It does not count as usage." />
      <div className="grid gap-6 lg:grid-cols-[22rem_minmax(0,1fr)] lg:items-start">
        <form onSubmit={submit} className="flex flex-col gap-5 rounded-xl border bg-card p-4 sm:p-6">
          <Field>
            <Label htmlFor="play-url">URL</Label>
            <Input {...field('url')} type="text" inputMode="url" required />
            {hint('url', 'The page to scrape. If the URL has no scheme, the page adds https://.')}
          </Field>
          {FLAGS.map(([name, label, on, text]) => (
            <Field key={name} className="gap-1">
              <Label className="pointer-coarse:min-h-11">
                <Checkbox name={name} aria-describedby={`play-${name}-hint`}
                  defaultChecked={run ? run.params[name] === true : on} />
                {label}
              </Label>
              {hint(name, text)}
            </Field>
          ))}
          <details ref={more} open={moreOpen} className="group">
            <summary className="-mx-2 flex w-fit cursor-pointer list-none items-center gap-1.5 rounded-md px-2 py-1 text-sm font-medium hover:bg-muted pointer-coarse:min-h-11 [&::-webkit-details-marker]:hidden">
              <ChevronRight aria-hidden="true" className="size-4 transition-transform duration-120 group-open:rotate-90" />
              More options
            </summary>
            <div className="flex flex-col gap-5 pt-4">
              {TEXT.map(([name, label, text, mode]) => (
                <Field key={name}>
                  <Label htmlFor={`play-${name}`}>{label}</Label>
                  <Input {...field(name)} inputMode={mode} />
                  {hint(name, text)}
                </Field>
              ))}
              <Field>
                <Label htmlFor="play-extract_rules">Extract rules (JSON)</Label>
                <Textarea {...field('extract_rules')} rows={3} ref={rules} aria-invalid={rulesBad || undefined}
                  aria-describedby={`play-extract_rules-hint${rulesBad ? ' play-extract_rules-error' : ''}`} />
                {hint('extract_rules', 'Names and CSS selectors as JSON, for example {"title": "h1"}.')}
                {rulesBad && <FieldError id="play-extract_rules-error">{RULES_ERROR}</FieldError>}
              </Field>
            </div>
          </details>
          <Button type="submit" disabled={busy} className="h-10 w-full">{busy ? 'Running…' : 'Run'}</Button>
        </form>
        <Tabs defaultValue="body" className="min-w-0 overflow-hidden rounded-xl border bg-card">
          <div className="flex min-h-14 flex-wrap items-center gap-x-4 gap-y-2 border-b px-4 py-3">
            <StatusLine tone={run?.error && 'error'} className="my-0 me-auto wrap-anywhere">{statusText(run, seconds)}</StatusLine>
            {result && (
              <TabsList>
                <TabsTrigger value="body">Body</TabsTrigger>
                <TabsTrigger value="headers">Headers</TabsTrigger>
                <TabsTrigger value="curl">curl</TabsTrigger>
              </TabsList>
            )}
          </div>
          {/* A thin brass line with no fixed end while a run is busy. It is off with reduced motion. */}
          {busy && (
            <div aria-hidden="true" className="h-0.5 overflow-hidden motion-reduce:hidden">
              <div className="h-full w-1/3 animate-[play-progress_1.2s_ease-in-out_infinite] bg-gold" />
            </div>
          )}
          {result && (
            <section aria-label="Result">
              <TabsContent value="body" className={PANEL}>
                {result.binary ? <p className="font-sans">{result.body}</p>
                  : result.body ? <pre>{result.body}</pre>
                    : <p className="font-sans text-muted-foreground">The body is empty.</p>}
                {result.truncated && <p className="mt-4 font-sans text-muted-foreground">The body is cut at 2 MB.</p>}
              </TabsContent>
              <TabsContent value="headers" className={PANEL}>
                <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-6 gap-y-1">
                  {Object.entries(result.headers).map(([name, value]) => (
                    <Fragment key={name}><dt className="text-muted-foreground">{name}</dt><dd>{value}</dd></Fragment>
                  ))}
                </dl>
              </TabsContent>
              <TabsContent value="curl" className={PANEL}>
                <p className="mb-4 font-sans text-muted-foreground">Run the same request with your key:</p>
                {/* The lines do not wrap. The panel scrolls sideways for a long line. */}
                <pre className="whitespace-pre"><code>{curl(run.params)}</code></pre>
              </TabsContent>
            </section>
          )}
        </Tabs>
      </div>
    </>
  )
}

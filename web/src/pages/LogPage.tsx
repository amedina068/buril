import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { CircleAlert } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { cn } from '@/lib/utils'
import { request } from '../api'
import type { LogPage as Page, LogRow as Row } from '../api-types'
import { TableScroll } from '../components/TableScroll'
import { Time } from '../components/Time'
import { Alert } from '../components/ui/alert'
import { Button } from '../components/ui/button'
import { Checkbox } from '../components/ui/checkbox'
import { Field, FieldDescription } from '../components/ui/field'
import { Input } from '../components/ui/input'
import { Label } from '../components/ui/label'
import { NativeSelect } from '../components/ui/native-select'
import { Skeleton } from '../components/ui/skeleton'

type Filters = { label: string; host: string; errors: boolean }

const PHRASES: Record<number, string> = { 301: 'Moved Permanently', 302: 'Found',
  304: 'Not Modified', 400: 'Bad Request', 401: 'Unauthorized', 403: 'Forbidden', 404: 'Not Found',
  407: 'Proxy Authentication Required', 408: 'Request Timeout', 410: 'Gone',
  429: 'Too Many Requests', 500: 'Internal Server Error', 502: 'Bad Gateway',
  503: 'Service Unavailable', 504: 'Gateway Timeout' }
const NONE: Filters = { label: '', host: '', errors: false }
const COLUMNS = ['Time', 'Key', 'Host', 'Status', 'Duration', 'Error']
// Dense rows: 36 px high, 13 px text, one line each. The table scrolls sideways in its box.
const CELL = 'h-9 border-b px-3 py-1.5 whitespace-nowrap'
const HEAD = 'h-10 border-b px-3 py-0 text-start text-xs font-medium tracking-[0.06em] whitespace-nowrap text-muted-foreground uppercase'

/** A query string of the values that are not empty. */
const search = (values: Record<string, string>) =>
  new URLSearchParams(Object.entries(values).filter(([, value]) => value))

/** The filters in the page URL, so that a reload keeps them. */
function readUrl(): Filters {
  const query = new URLSearchParams(location.search)
  return { label: query.get('key') ?? '', host: query.get('host') ?? '', errors: query.get('errors') === '1' }
}

function writeUrl({ label, host, errors }: Filters) {
  const query = search({ key: label, host, errors: errors ? '1' : '' })
  history.replaceState(null, '', query.size ? `${location.pathname}?${query}` : location.pathname)
}

/** The status label of a log row. */
function statusLabel({ status, kind }: Row) {
  if (kind === 'timeout') return 'Timeout'
  if (kind === 'challenge') return 'Blocked'
  if (status >= 200 && status < 300) return `${status} OK`
  return `${status} ${PHRASES[status] ?? ''}`.trim()
}

export function LogPage() {
  const [filters, setFilters] = useState(readUrl)
  const [draft, setDraft] = useState(filters)
  const change = (part: Partial<Filters>) => setDraft((old) => ({ ...old, ...part }))
  const [paged, setPaged] = useState(false)
  const end = useRef<HTMLParagraphElement>(null)
  const labels = useQuery({ queryKey: ['log-labels'], queryFn: () => request<string[]>('/log/labels') })
  const log = useInfiniteQuery({
    queryKey: ['log', filters],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => {
      const { label, host, errors } = filters
      const before = pageParam ? String(pageParam) : ''
      return request<Page>(`/log?${search({ before, label, host, errors: errors ? '1' : '' })}`)
    },
    // A page can have fewer than 50 rows and still have a next page, so only next_before counts.
    // next_before must go down, or the search of empty windows below can never stop.
    getNextPageParam: (last, _, param) =>
      last.next_before && (!param || last.next_before < param) ? last.next_before : undefined,
    // A refetch reads every loaded page again, and a sparse walk can hold many empty windows.
    refetchOnWindowFocus: false,
    staleTime: 60_000,
  })
  const rows = log.data?.pages.flatMap((page) => page.rows)
  // A combined filter reads one id window for each page, so a page can be empty and not the end.
  const searching = log.hasNextPage && log.data?.pages.at(-1)?.rows.length === 0 && !log.isError
  const { fetchNextPage, isFetchingNextPage } = log
  useEffect(() => {
    if (searching && !isFetchingNextPage) void fetchNextPage()
  }, [searching, isFetchingNextPage, fetchNextPage])
  // The Load more button goes away on the last page. Keep the keyboard focus in the list.
  const ended = paged && !log.hasNextPage
  useEffect(() => {
    if (ended) end.current?.focus()
  }, [ended])
  const apply = (next: Filters) => {
    setDraft(next)
    setFilters(next)
    setPaged(false)
    writeUrl(next)
  }
  const clear = () => {
    apply(NONE)
    document.getElementById('log-label')?.focus()
  }
  const filtered = !!(filters.label || filters.host || filters.errors)
  const empty = rows?.length === 0 && !log.hasNextPage
  const status = log.isPending ? 'Loading the log…'
    : searching ? 'Searching older requests…'
    : !rows ? ''
    : rows.length ? `${rows.length} ${rows.length === 1 ? 'row' : 'rows'} shown.`
    : filtered && empty ? 'No rows match these filters.' : ''
  // Skeleton rows hold the place of the first page, or of the next rows while the search goes on.
  const waiting = log.isPending ? [1, 2, 3, 4, 5] : searching ? [1] : []
  return (
    <>
      <h1 className="mb-2">Log</h1>
      <p className="mt-0 mb-8 text-muted-foreground">One row for each request, newest first.</p>
      <form className="my-0 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:flex lg:items-start" aria-label="Filters"
        onSubmit={(event) => {
          event.preventDefault()
          apply({ ...draft, host: draft.host.trim() })
        }}>
        <Field className="lg:w-56">
          <Label htmlFor="log-label">Key</Label>
          <NativeSelect id="log-label" className="w-full" value={draft.label}
            onChange={(event) => change({ label: event.target.value })}>
            <option value="">All keys</option>
            {labels.data?.map((label) => <option key={label}>{label}</option>)}
          </NativeSelect>
        </Field>
        <Field className="lg:w-80">
          <Label htmlFor="log-host">Host</Label>
          <Input id="log-host" value={draft.host} aria-describedby="log-host-hint" autoCapitalize="off"
            autoCorrect="off" spellCheck={false} onChange={(event) => change({ host: event.target.value })} />
          <FieldDescription id="log-host-hint">A host name or a URL, for example example.com</FieldDescription>
        </Field>
        <Label className="h-10 font-normal lg:mt-7 pointer-coarse:min-h-11">
          <Checkbox checked={draft.errors} onChange={(event) => change({ errors: event.target.checked })} />
          Errors only
        </Label>
        <div className="flex flex-wrap gap-2 lg:mt-7">
          <Button type="submit" className="h-10">Apply filters</Button>
          <Button type="button" variant="outline" className="h-10" onClick={clear}>Clear filters</Button>
        </div>
      </form>
      {log.error && (
        <Alert variant="destructive" role="alert" className="mt-6">
          <CircleAlert aria-hidden="true" />
          {log.error.message}
        </Alert>
      )}
      <p role="status" className="mt-8 mb-3 min-h-5 text-sm text-muted-foreground">{status}</p>
      {empty && (
        <div className="rounded-xl border border-dashed px-6 py-10 text-center text-muted-foreground">
          {filtered ? <Button variant="outline" className="h-10" onClick={clear}>Clear filters</Button> : (
            <p className="my-0">No requests yet. Run a test in the Playground, or send a request to{' '}
              <code className="font-mono text-foreground">{location.origin}/api/v1/</code>.</p>
          )}
        </div>
      )}
      {(!!rows?.length || !!waiting.length) && (
        <TableScroll label="Log rows" className="rounded-xl border">
          {/* The frame is a hairline, so the last row needs no line of its own. */}
          <table className="my-0 w-full text-[13px] leading-5 [&_tbody>tr:last-child>td]:border-b-0">
            <thead>
              <tr>
                {COLUMNS.map((name) => (
                  <th key={name} scope="col" className={cn(HEAD, name === 'Duration' && 'text-end')}>{name}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows?.map((row) => {
                const ok = row.kind === 'ok'
                return (
                  <tr key={row.id} className="hover:bg-muted/60">
                    <td className={CELL}><Time iso={row.created_at} /></td>
                    <td className={CELL}>{row.key_label}</td>
                    <td className={CELL}>{row.host}</td>
                    <td className={cn(CELL, !ok && 'text-garnet')}>
                      <span aria-hidden="true" className={cn('me-2 inline-block size-2 rounded-full', ok ? 'bg-jade' : 'bg-garnet')} />
                      {statusLabel(row)}
                    </td>
                    <td className={cn(CELL, 'text-end')}>{row.duration_ms.toLocaleString()} ms</td>
                    {/* The error takes the width that is left. */}
                    <td className={cn(CELL, 'w-full max-w-0')}>
                      {/* One line in the row. A click, a tap or Enter shows the full text. */}
                      {row.error && (
                        <details className="group">
                          <summary className="block min-w-40 cursor-pointer truncate group-open:whitespace-normal [&::-webkit-details-marker]:hidden">
                            {row.error}
                          </summary>
                        </details>
                      )}
                    </td>
                  </tr>
                )
              })}
              {waiting.map((n) => (
                <tr key={`wait-${String(n)}`} aria-hidden="true">
                  {COLUMNS.map((name) => <td key={name} className={CELL}><Skeleton className="h-3.5 min-w-12" /></td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </TableScroll>
      )}
      {ended && (
        <p ref={end} tabIndex={-1} className="my-8 flex items-center gap-4 text-sm text-muted-foreground before:h-px before:flex-1 before:bg-border after:h-px after:flex-1 after:bg-border">
          End of the log.
        </p>
      )}
      {log.hasNextPage && (
        <div className="mt-6 flex justify-center">
          <Button variant="outline" className="h-10" disabled={isFetchingNextPage || searching} onClick={() => {
            setPaged(true)
            void fetchNextPage()
          }}>
            {searching ? 'Searching…' : isFetchingNextPage ? 'Loading…' : 'Load more'}
          </Button>
        </div>
      )}
    </>
  )
}

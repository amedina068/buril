import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { LoaderCircle, Plus } from 'lucide-react'
import { Fragment, useRef, useState, type ReactNode } from 'react'
import { cn } from '@/lib/utils'
import { request, type ApiError } from '../api'
import type { CheckResult as Check, ProxyRow as Proxy } from '../api-types'
import { Dialog, type Close } from '../components/Dialog'
import { ErrorText } from '../components/ErrorText'
import { Field } from '../components/Field'
import { EmptyState, ListError, ListSkeleton, StatusLine, type Tone } from '../components/States'
import { TableScroll } from '../components/TableScroll'
import { Time } from '../components/Time'
import { Button } from '../components/ui/button'
import { Checkbox } from '../components/ui/checkbox'
import { Label } from '../components/ui/label'
import { Table, TableCell, TableHead } from '../components/ui/table'
import { useOnce } from '../useOnce'

const dot = (color: string) => <span aria-hidden="true" className={`me-1.5 inline-block size-2 rounded-full ${color}`} />

/**
 * The masked proxy URL. It can break only after a run of /, : or @, so a host or a port stays
 * whole. A part that is wider than the line still breaks, but a table column fits the widest part.
 */
const url = (display: string) => (
  <code className="font-mono wrap-break-word">
    {display.split(/(?<=[/:@])(?=[^/:@])/).map((part, index) => <Fragment key={index}>{index > 0 && <wbr />}{part}</Fragment>)}
  </code>
)

/** The values of a proxy, for a table row and for a phone card. State is a dot and a word. */
function values(proxy: Proxy): [string, ReactNode][] {
  const check = proxy.last_check_ok
    ? `OK, exit IP ${proxy.last_exit_ip}`
    : `Failed: ${proxy.last_check_error}`
  return [
    ['Proxy', proxy.error ? <span className="text-garnet">{proxy.error}</span>
      : <span className="text-muted-foreground">{url(proxy.display)}</span>],
    ['Country', proxy.country?.toUpperCase() ?? 'Any'],
    ['Premium proxy', proxy.premium ? 'Yes' : 'No'],
    ['Enabled', <>{dot(proxy.enabled ? 'bg-jade' : 'bg-muted-foreground')}{proxy.enabled ? 'Yes' : 'No'}</>],
    ['Last check', proxy.last_check_at ? (
      <>
        <span className="whitespace-nowrap">{dot(proxy.last_check_ok ? 'bg-jade' : 'bg-garnet')}<Time iso={proxy.last_check_at} /></span>
        <span className="block text-muted-foreground">{check}</span>
      </>
    ) : 'Never'],
  ]
}

export function ProxiesPage() {
  const client = useQueryClient()
  const list = useQuery({ queryKey: ['proxies'], queryFn: () => request<Proxy[]>('/proxies') })
  const [editing, setEditing] = useState<Proxy | 'new' | null>(null)
  const [deleting, setDeleting] = useState<Proxy | null>(null)
  const [result, setResult] = useState<[ReactNode, Tone?]>([''])
  const once = useOnce()
  const check = useMutation<Check, ApiError, Proxy>({
    mutationFn: (proxy) => request<Check>(`/proxies/${proxy.id}/test`, { method: 'POST' }),
    onMutate: (proxy) => setResult([`Testing ${proxy.label}…`]),
    onSuccess: (r, proxy) => setResult(r.ok
      ? [`${proxy.label}: the test passed. Exit IP ${r.exit_ip}, ${r.latency_ms} ms.`, 'ok']
      : [`${proxy.label}: the test failed. ${r.reason}`, 'error']),
    onError: (error, proxy) =>
      setResult([<>{proxy.label}: the test failed. <ErrorText error={error} action="Test" /></>, 'error']),
    // After a 401, a list read goes to the login page. So the list loads again only after a login.
    onSettled: (_, error) => error?.status !== 401 && client.invalidateQueries({ queryKey: ['proxies'] }),
  })
  const close: Close = (message) => {
    setEditing(null)
    setDeleting(null)
    if (message) setResult([message, 'ok'])
  }
  // A dialog clears the status line. Then a message that is the same as the last one is announced again.
  const open = (dialog: () => void) => {
    setResult([''])
    dialog()
  }
  // The table and the phone cards show the same buttons. CSS shows one of the two.
  const actions = (proxy: Proxy) => {
    const testing = check.isPending && check.variables.id === proxy.id
    return (
      <div className="-ms-3 flex gap-1">
        <Button variant="ghost" className="h-8" disabled={!!proxy.error || check.isPending}
          aria-label={`${testing ? 'Testing…' : 'Test'} ${proxy.label}`}
          onClick={() => once(() => check.mutateAsync(proxy))}>
          {testing && <LoaderCircle aria-hidden="true" className="animate-spin" />}
          {testing ? 'Testing…' : 'Test'}
        </Button>
        <Button variant="ghost" className="h-8" aria-label={`Edit ${proxy.label}`}
          onClick={() => open(() => setEditing(proxy))}>Edit</Button>
        <Button variant="ghost" className="h-8" aria-label={`Delete ${proxy.label}`}
          onClick={() => open(() => setDeleting(proxy))}>Delete</Button>
      </div>
    )
  }
  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="mb-2">Proxies</h1>
          <p className="text-muted-foreground">
            Requests use the enabled proxies of the pool. Test a proxy after you add it.
          </p>
        </div>
        <Button onClick={() => open(() => setEditing('new'))}><Plus aria-hidden="true" />Add proxy</Button>
      </div>
      <StatusLine tone={result[1]} className="wrap-anywhere">{result[0] || (list.isPending && 'Loading the proxies…')}</StatusLine>
      {list.isPending && <ListSkeleton />}
      <ListError what="proxies" query={list} />
      {list.data?.length === 0 && (
        <EmptyState title="No proxies yet." text={<>Requests go direct, and <code className="font-mono">premium_proxy</code>
          {' '}and <code className="font-mono">country_code</code> have no effect.</>} />
      )}
      {!!list.data?.length && (
        <>
          <div className="overflow-hidden rounded-xl border max-sm:hidden [&>[role=region]]:-outline-offset-2">
            <TableScroll label="Proxies">
              <Table>
                <thead>
                  <tr>
                    {['Label', 'Proxy', 'Country', 'Premium proxy', 'Enabled', 'Last check', 'Actions'].map(
                      (name) => <TableHead key={name}>{name}</TableHead>)}
                  </tr>
                </thead>
                <tbody>
                  {list.data.map((proxy) => (
                    <tr key={proxy.id} className={cn(!proxy.enabled && 'text-muted-foreground')}>
                      <TableHead scope="row" className="wrap-anywhere">{proxy.label}</TableHead>
                      {values(proxy).map(([name, value]) => <TableCell key={name}>{value}</TableCell>)}
                      <TableCell>{actions(proxy)}</TableCell>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </TableScroll>
          </div>
          <ul aria-label="Proxies" className="my-4 grid gap-3 sm:hidden">
            {list.data.map((proxy) => (
              <li key={proxy.id} className={cn('min-w-0 rounded-xl border bg-card p-4', !proxy.enabled && 'text-muted-foreground')}>
                <h2 className="mb-3 text-base font-semibold wrap-anywhere">{proxy.label}</h2>
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
                  {values(proxy).map(([name, value]) => (
                    <Fragment key={name}><dt className="text-muted-foreground">{name}</dt><dd className="min-w-0">{value}</dd></Fragment>
                  ))}
                </dl>
                <div className="mt-3">{actions(proxy)}</div>
              </li>
            ))}
          </ul>
        </>
      )}
      {editing && <ProxyForm proxy={editing === 'new' ? null : editing} onClose={close} />}
      {deleting && <DeleteProxy proxy={deleting} onClose={close} />}
    </>
  )
}

/**
 * A mutation that refreshes the list and then closes its dialog with a message. The list
 * refreshes first, so a deleted row is gone and the Dialog sends the focus to the heading.
 */
function useChange<T>(fn: () => Promise<T>, onClose: Close, message: (data: T) => string) {
  const client = useQueryClient()
  return useMutation<T, ApiError>({
    mutationFn: fn,
    onSuccess: async (data) => {
      await client.invalidateQueries({ queryKey: ['proxies'] })
      onClose(message(data))
    },
  })
}

const FIELDS = ['label', 'url', 'country']

function ProxyForm({ proxy, onClose }: { proxy: Proxy | null; onClose: Close }) {
  const [form, setForm] = useState({
    label: proxy?.label ?? '', url: '', country: proxy?.country ?? '',
    premium: proxy?.premium ?? false, enabled: proxy?.enabled ?? true,
  })
  const once = useOnce()
  const save = useChange(() => {
    const body = { label: form.label, url: form.url || null, country: form.country || null,
      premium: form.premium }
    // On edit, url null keeps the stored URL, and PUT also replaces enabled.
    return proxy
      ? request<Proxy>(`/proxies/${proxy.id}`, { method: 'PUT', body: { ...body, enabled: form.enabled } })
      : request<Proxy>('/proxies', { method: 'POST', body })
  }, onClose, (saved) => `Proxy ${saved.label} ${proxy ? 'saved' : 'added'}.`)
  const field = (name: 'label' | 'url' | 'country') => ({
    prefix: 'proxy', name, error: save.error, value: form[name], autoComplete: 'off', spellCheck: false,
    onChange: (event: { target: { value: string } }) =>
      setForm({ ...form, [name]: event.target.value }),
  })
  // A check box, as in the Playground: the form saves on Save, so the control must not look instant.
  const toggle = (name: 'premium' | 'enabled', label: string, hint: string) => (
    <div className="my-4 grid gap-1">
      <Label className="pointer-coarse:min-h-11">
        <Checkbox id={`proxy-${name}`} checked={form[name]} aria-describedby={`proxy-${name}-hint`}
          onChange={(event) => setForm({ ...form, [name]: event.target.checked })} />
        {label}
      </Label>
      <p id={`proxy-${name}-hint`} className="text-sm text-muted-foreground">{hint}</p>
    </div>
  )
  const at = 'Write @ in the user name or password as %40.'
  return (
    <Dialog title={proxy ? 'Edit proxy' : 'Add proxy'} onClose={() => onClose()}>
      <form onSubmit={(event) => {
        event.preventDefault()
        // The focus goes to the field with the error, else it stays on Save.
        once(() => save.mutateAsync().catch((error: ApiError) =>
          document.getElementById(`proxy-${error.field}`)?.focus()))
      }}>
        {!proxy && <p>Every scrape uses this proxy at once. Test it after you save.</p>}
        <Field label="Label" required maxLength={100} {...field('label')} />
        <Field label="Proxy URL" type="url" autoCapitalize="off"
          placeholder="http://user:password@proxy.example.com:8080"
          hint={proxy ? `Leave this empty to keep the stored URL. ${at}` : at} {...field('url')} />
        <Field label="Country" hint="Two letters, for example us. Empty means any country."
          maxLength={2} {...field('country')} />
        {toggle('premium', 'Premium proxy', 'Use this proxy only for requests with premium_proxy=true.')}
        {proxy && toggle('enabled', 'Enabled', 'Requests can use this proxy.')}
        {save.error && !FIELDS.includes(save.error.field) && <p role="alert" className="text-garnet"><ErrorText error={save.error} action="Save" /></p>}
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="outline" onClick={() => onClose()}>Cancel</Button>
          <Button type="submit" aria-disabled={save.isPending || undefined}>
            {save.isPending ? 'Saving…' : 'Save'}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}

function DeleteProxy({ proxy, onClose }: { proxy: Proxy; onClose: Close }) {
  const cancel = useRef<HTMLButtonElement>(null)
  const once = useOnce()
  const remove = useChange(() => request(`/proxies/${proxy.id}`, { method: 'DELETE' }), onClose,
    () => `Proxy ${proxy.label} deleted.`)
  return (
    <Dialog title="Delete proxy" onClose={() => onClose()} initialFocus={cancel} alert>
      <p className="my-4 wrap-anywhere">Delete {proxy.label}? Requests stop using this proxy at once.</p>
      {!proxy.error && <p className="my-4">Proxy URL: {url(proxy.display)}</p>}
      {remove.error && <p role="alert" className="my-4 text-garnet"><ErrorText error={remove.error} action="Delete" /></p>}
      <div className="mt-6 flex justify-end gap-2">
        <Button variant="outline" ref={cancel} onClick={() => onClose()}>Cancel</Button>
        <Button className="bg-garnet text-background hover:bg-garnet/85" aria-disabled={remove.isPending || undefined}
          onClick={() => once(() => remove.mutateAsync())}>
          {remove.isPending ? 'Deleting…' : 'Delete'}
        </Button>
      </div>
    </Dialog>
  )
}

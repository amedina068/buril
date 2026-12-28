import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleAlert, LoaderCircle, Plus } from 'lucide-react'
import { Fragment, useRef, useState, type ReactNode } from 'react'
import { cn } from '@/lib/utils'
import { request, type ApiError } from '../api'
import type { CheckResult as Check, ProxyRow as Proxy } from '../api-types'
import { Dialog, type Close } from '../components/Dialog'
import { Field } from '../components/Field'
import { TableScroll } from '../components/TableScroll'
import { Time } from '../components/Time'
import { Alert } from '../components/ui/alert'
import { Button } from '../components/ui/button'
import { Label } from '../components/ui/label'
import { Switch } from '../components/ui/switch'
import { useOnce } from '../useOnce'

const HEAD = 'h-10 text-xs font-medium tracking-[0.06em] whitespace-nowrap text-muted-foreground uppercase'
const dot = (color: string) => <span aria-hidden="true" className={`me-1.5 inline-block size-2 rounded-full ${color}`} />

/** The values of a proxy, for a table row and for a phone card. State is a dot and a word. */
function values(proxy: Proxy): [string, ReactNode][] {
  const check = proxy.last_check_ok
    ? `OK, exit IP ${proxy.last_exit_ip}`
    : `Failed: ${proxy.last_check_error}`
  return [
    ['Proxy', proxy.error ? <span className="text-garnet">{proxy.error}</span>
      : <code className="font-mono break-all text-muted-foreground">{proxy.display}</code>],
    ['Country', proxy.country?.toUpperCase() ?? 'Any'],
    ['Premium', proxy.premium ? 'Yes' : 'No'],
    ['Enabled', <>{dot(proxy.enabled ? 'bg-jade' : 'bg-muted-foreground')}{proxy.enabled ? 'Yes' : 'No'}</>],
    ['Last check', proxy.last_check_at ? (
      <>
        {dot(proxy.last_check_ok ? 'bg-jade' : 'bg-garnet')}<Time iso={proxy.last_check_at} />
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
  const [result, setResult] = useState('')
  const once = useOnce()
  const check = useMutation<Check, ApiError, Proxy>({
    mutationFn: (proxy) => request<Check>(`/proxies/${proxy.id}/test`, { method: 'POST' }),
    onMutate: (proxy) => setResult(`Testing ${proxy.label}…`),
    onSuccess: (r, proxy) => setResult(r.ok
      ? `${proxy.label}: the test passed. Exit IP ${r.exit_ip}, ${r.latency_ms} ms.`
      : `${proxy.label}: the test failed. ${r.reason}`),
    onError: (error, proxy) => setResult(`${proxy.label}: the test failed. ${error.message}`),
    onSettled: () => client.invalidateQueries({ queryKey: ['proxies'] }),
  })
  const close: Close = (message) => {
    setEditing(null)
    setDeleting(null)
    if (message) setResult(message)
  }
  // A dialog clears the status line. Then a message that is the same as the last one is announced again.
  const open = (dialog: () => void) => {
    setResult('')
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
          <p className="my-0 text-muted-foreground">
            Requests use the enabled proxies of the pool. Test a proxy after you add it.
          </p>
        </div>
        <Button onClick={() => open(() => setEditing('new'))}><Plus aria-hidden="true" />Add proxy</Button>
      </div>
      <p role="status">{result}</p>
      {list.isPending && (
        <div className="grid gap-2">
          <span className="sr-only">Loading proxies…</span>
          {[1, 2, 3].map((n) => <div key={n} className="h-11 animate-pulse rounded-md bg-muted" />)}
        </div>
      )}
      {list.error && (
        <Alert variant="destructive" className="items-center">
          <CircleAlert aria-hidden="true" />
          <p role="alert" className="my-0 flex-1">Cannot load the proxies. {list.error.message}</p>
          <Button variant="outline" className="h-8 text-foreground" onClick={() => list.refetch()}>Try again</Button>
        </Alert>
      )}
      {list.data?.length === 0 && (
        <p className="rounded-xl border border-dashed p-8 text-center text-muted-foreground">
          No proxies yet. Requests go direct, and <code className="font-mono">premium_proxy</code> and{' '}
          <code className="font-mono">country_code</code> have no effect.
        </p>
      )}
      {!!list.data?.length && (
        <>
          <div className="overflow-hidden rounded-xl border max-sm:hidden [&>[role=region]]:-outline-offset-2">
            <TableScroll label="Proxies">
              <table className="my-0 w-full text-sm [&_tbody_tr:last-child>*]:border-b-0">
                <thead>
                  <tr>
                    {['Label', 'Proxy', 'Country', 'Premium', 'Enabled', 'Last check', 'Actions'].map(
                      (name) => <th key={name} scope="col" className={HEAD}>{name}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {list.data.map((proxy) => (
                    <tr key={proxy.id} className={cn(!proxy.enabled && 'text-muted-foreground')}>
                      <th scope="row" className="font-medium">{proxy.label}</th>
                      {values(proxy).map(([name, value]) => <td key={name}>{value}</td>)}
                      <td>{actions(proxy)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableScroll>
          </div>
          <ul aria-label="Proxies" className="my-4 grid gap-3 sm:hidden">
            {list.data.map((proxy) => (
              <li key={proxy.id} className={cn('rounded-xl border bg-card p-4', !proxy.enabled && 'text-muted-foreground')}>
                <h2 className="mt-0 mb-3 text-base">{proxy.label}</h2>
                <dl className="my-0 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
                  {values(proxy).map(([name, value]) => (
                    <Fragment key={name}><dt className="text-muted-foreground">{name}</dt><dd className="ms-0 min-w-0">{value}</dd></Fragment>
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
  const toggle = (name: 'premium' | 'enabled', label: string, hint: string) => (
    <div className="my-4 flex items-center justify-between gap-4 pointer-coarse:min-h-11">
      <div>
        <Label htmlFor={`proxy-${name}`}>{label}</Label>
        <p id={`proxy-${name}-hint`} className="my-0 text-sm text-muted-foreground">{hint}</p>
      </div>
      <Switch id={`proxy-${name}`} checked={form[name]} aria-describedby={`proxy-${name}-hint`}
        onChange={(event) => setForm({ ...form, [name]: event.target.checked })} />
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
        {toggle('premium', 'Premium', 'Use this proxy only for requests with premium_proxy=true.')}
        {proxy && toggle('enabled', 'Enabled', 'Requests can use this proxy.')}
        {save.error && !FIELDS.includes(save.error.field) && <p role="alert">{save.error.message}</p>}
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
      <p>Delete {proxy.label}? Requests stop using this proxy at once.</p>
      {!proxy.error && <p>Proxy URL: <code className="font-mono break-all">{proxy.display}</code></p>}
      {remove.error && <p role="alert">{remove.error.message}</p>}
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

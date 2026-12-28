import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleAlert, Plus, TriangleAlert } from 'lucide-react'
import { Fragment, useEffect, useRef, useState, type ReactNode, type SubmitEvent } from 'react'
import { request, type ApiError } from '../api'
import type { CreatedKey, KeyRow as Key } from '../api-types'
import { Dialog, type Close } from '../components/Dialog'
import { Field } from '../components/Field'
import { TableScroll } from '../components/TableScroll'
import { Time } from '../components/Time'
import { Alert } from '../components/ui/alert'
import { Badge } from '../components/ui/badge'
import { Button } from '../components/ui/button'
import { Card } from '../components/ui/card'
import { FieldError } from '../components/ui/field'
import { Input } from '../components/ui/input'
import { Label } from '../components/ui/label'
import { Skeleton } from '../components/ui/skeleton'
import { Table, TableCell, TableHead } from '../components/ui/table'
import { cn } from '../lib/utils'
import { useOnce } from '../useOnce'

type Form = { name: string; monthly_quota: string; max_concurrency: string }

const ACTIONS = 'mt-6 flex flex-wrap justify-end gap-2'
const POSITIVE = 'Use a whole number above 0, or leave it empty.'
const HINTS: Partial<Record<keyof Form, string>> = {
  monthly_quota: 'The number of API calls in one UTC month. Leave it empty for no limit.',
  max_concurrency: 'The number of requests that can run at the same time. Leave it empty for no limit.',
}

/** The usage of a key starts again at 0 on the first day of the next UTC month. */
function state(key: Key) {
  if (key.revoked_at) return <><Badge>Revoked</Badge> <Time iso={key.revoked_at} /></>
  if (key.monthly_quota === null || key.used < key.monthly_quota) return <Badge variant="jade">Active</Badge>
  const now = new Date()
  const reset = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + 1, 1))
  return (
    <>
      <Badge variant="amber">Quota reached</Badge>{' '}
      <span className="text-muted-foreground">Resets on {reset.toISOString().slice(0, 10)} (UTC).</span>
    </>
  )
}

// The values of a key: in the table from 640 px, in a card on a phone.
const VALUES: [string, (key: Key) => ReactNode][] = [
  ['Prefix', (key) => <code className="font-mono">{key.prefix}…</code>],
  ['Used this month', (key) => (
    <>
      {key.used.toLocaleString()}
      {key.monthly_quota !== null && <span className="text-muted-foreground"> of {key.monthly_quota.toLocaleString()}</span>}
    </>
  )],
  ['Concurrency', (key) => key.max_concurrency ?? 'No limit'],
  ['Last used', (key) => (key.last_used_at ? <Time iso={key.last_used_at} /> : 'Never')],
  ['State', state],
]

export function KeysPage() {
  const list = useQuery({ queryKey: ['keys'], queryFn: () => request<Key[]>('/keys') })
  const [creating, setCreating] = useState(false)
  const [revoking, setRevoking] = useState<Key | null>(null)
  const [result, setResult] = useState('')
  const closeRevoke: Close = (message) => {
    setRevoking(null)
    if (message) setResult(message)
  }
  // Also after an error: "Try again" shows the skeleton until the answer.
  const loading = !list.data && list.isFetching
  const create = <Button onClick={() => setCreating(true)}><Plus aria-hidden="true" />Create key</Button>
  const revoke = (key: Key) => !key.revoked_at && (
    <Button variant="ghost" className="h-8 text-garnet hover:bg-garnet/10" aria-label={`Revoke ${key.name}`}
      onClick={() => setRevoking(key)}>Revoke</Button>
  )
  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="mb-1">Keys</h1>
          <p className="my-0 text-muted-foreground">
            API keys for <code className="font-mono text-sm">/api/v1/</code>. You see a full key one time only.
          </p>
        </div>
        {create}
      </div>
      <p role="status" className="my-3 min-h-5 text-sm">{result}</p>
      {loading && (
        <div className="grid gap-3 rounded-xl border p-3">
          <p className="sr-only">Loading…</p>
          {[1, 2, 3].map((row) => <Skeleton key={row} className="h-8" />)}
        </div>
      )}
      {list.error && !loading && (
        <Alert variant="destructive" className="items-center">
          <CircleAlert aria-hidden="true" />
          <p role="alert" className="my-0 flex-1">Cannot load the keys. {list.error.message}</p>
          <Button variant="outline" className="text-foreground" onClick={() => list.refetch()}>Try again</Button>
        </Alert>
      )}
      {list.data?.length === 0 && (
        <Card className="grid justify-items-center gap-2 py-12 text-center">
          {/* A short note, not a section of the page, so it is not a heading. */}
          <p className="my-0 text-base font-semibold">No API keys yet.</p>
          <p className="mt-0 mb-2 text-muted-foreground">
            Create a key to send requests to <code className="font-mono">/api/v1/</code>.
          </p>
          {create}
        </Card>
      )}
      {!!list.data?.length && (
        <>
          {/* The covers of the scroll box take the card color. */}
          <div className="hidden rounded-xl border bg-card [--background:var(--card)] *:rounded-[11px] sm:block">
            <TableScroll label="Keys">
              <Table>
                <thead>
                  <tr>
                    {['Name', ...VALUES.map(([label]) => label)].map((label) => <TableHead key={label}>{label}</TableHead>)}
                    <TableHead><span className="sr-only">Actions</span></TableHead>
                  </tr>
                </thead>
                <tbody>
                  {list.data.map((key) => (
                    <tr key={key.id} className={key.revoked_at ? 'text-muted-foreground' : undefined}>
                      <TableHead scope="row">{key.name}</TableHead>
                      {VALUES.map(([label, value]) => <TableCell key={label}>{value(key)}</TableCell>)}
                      <TableCell className="text-end">{revoke(key)}</TableCell>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </TableScroll>
          </div>
          <ul aria-label="Keys" className="my-0 grid list-none gap-3 p-0 sm:hidden">
            {list.data.map((key) => (
              <li key={key.id}>
                <Card className={cn('grid gap-3', key.revoked_at && 'text-muted-foreground')}>
                  <h2 className="my-0 text-base">{key.name}</h2>
                  <dl className="my-0 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
                    {VALUES.map(([label, value]) => (
                      <Fragment key={label}>
                        <dt className="text-muted-foreground">{label}</dt>
                        <dd className="ms-0">{value(key)}</dd>
                      </Fragment>
                    ))}
                  </dl>
                  {!key.revoked_at && <div className="-mb-2 flex justify-end">{revoke(key)}</div>}
                </Card>
              </li>
            ))}
          </ul>
        </>
      )}
      {creating && <CreateKey onClose={() => setCreating(false)} />}
      {revoking && <RevokeKey apiKey={revoking} onClose={closeRevoke} />}
    </>
  )
}

function CreateKey({ onClose }: { onClose: () => void }) {
  const client = useQueryClient()
  const [form, setForm] = useState<Form>({ name: '', monthly_quota: '', max_concurrency: '' })
  const [error, setError] = useState<{ field: string; message: string } | null>(null)
  const once = useOnce()
  const create = useMutation<CreatedKey, ApiError, object>({
    mutationFn: (body) => request('/keys', { method: 'POST', body }),
    gcTime: 0, // The raw key leaves the mutation cache when the dialog closes.
    onSuccess: () => client.invalidateQueries({ queryKey: ['keys'] }),
  })
  // The focus goes to the field with the error, else it stays on Create.
  const fail = (field: string, message: string) => {
    setError({ field, message })
    document.getElementById(`key-${field}`)?.focus()
  }
  const submit = (event: SubmitEvent) => {
    event.preventDefault()
    const numbers = ['monthly_quota', 'max_concurrency'] as const
    const bad = numbers.find((name) => form[name] && !/^[1-9]\d*$/.test(form[name]))
    if (bad) return fail(bad, POSITIVE)
    const number = (value: string) => (value ? Number(value) : null)
    const body = { name: form.name.trim(), monthly_quota: number(form.monthly_quota),
      max_concurrency: number(form.max_concurrency) }
    once(() => {
      setError(null)
      return create.mutateAsync(body).catch((failed: ApiError) => fail(failed.field, failed.message))
    })
  }
  const field = (name: keyof Form, label: string) => {
    const hint = HINTS[name]
    return (
      <Field prefix="key" name={name} label={label} hint={hint} error={error} value={form[name]}
        required={name === 'name'} maxLength={name === 'name' ? 100 : undefined}
        inputMode={hint ? 'numeric' : undefined} placeholder={hint ? 'No limit' : undefined}
        onChange={(event) => setForm({ ...form, [name]: event.target.value })} />
    )
  }
  // The app shows the key one time only, so Escape does not close it. Only Done closes it.
  // A close during the request would lose the key, so Cancel and Escape wait for the answer.
  return (
    <Dialog title={create.data ? 'Your new key' : 'Create key'} onClose={onClose}
      dismissible={!create.data && !create.isPending}>
      {create.data ? (
        <>
          <NewKey value={create.data.key} />
          <div className="mt-6 flex justify-end"><Button onClick={onClose}>Done</Button></div>
        </>
      ) : (
        <form onSubmit={submit} className="my-0">
          {field('name', 'Name')}
          {field('monthly_quota', 'Monthly quota')}
          {field('max_concurrency', 'Max concurrency')}
          {error && !(error.field in form) && <FieldError>{error.message}</FieldError>}
          <div className={ACTIONS}>
            <Button variant="outline" disabled={create.isPending} onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={create.isPending}>{create.isPending ? 'Creating…' : 'Create'}</Button>
          </div>
        </form>
      )}
    </Dialog>
  )
}

/** The key, shown this one time, selected, with Copy and a ready curl command. */
function NewKey({ value }: { value: string }) {
  const input = useRef<HTMLInputElement>(null)
  const command = useRef<HTMLElement>(null)
  const [status, setStatus] = useState('')
  const curl = `curl '${location.origin}/api/v1/?api_key=${value}&url=https://example.com'`
  useEffect(() => {
    input.current?.focus()
    input.current?.select()
  }, [])
  const copy = (text: string, what: 'key' | 'command') => async () => {
    try {
      await navigator.clipboard.writeText(text)
      setStatus(what === 'key' ? 'Key copied.' : 'Command copied.')
    } catch {
      // No clipboard, for example on plain http. The text stays selected for a manual copy.
      if (what === 'key') {
        input.current?.focus()
        input.current?.select()
      } else if (command.current) getSelection()?.selectAllChildren(command.current)
      setStatus(`Copy failed. Select the ${what} and copy it.`)
    }
  }
  return (
    <>
      <Alert className="mb-6">
        <TriangleAlert aria-hidden="true" className="text-gold-ink" />
        Copy this key now. You cannot see it again.
      </Alert>
      <Label htmlFor="new-key" className="mb-2">API key</Label>
      {/* The brass edge marks the one thing on this page that the owner must keep. */}
      <div className="flex gap-2">
        <Input id="new-key" ref={input} readOnly value={value} autoComplete="off" spellCheck={false}
          className="border-gold font-mono" />
        <Button variant="outline" className="h-10" onClick={copy(value, 'key')}>Copy key</Button>
      </div>
      <p role="status" className="my-2 min-h-5 text-sm">{status}</p>
      <p className="mt-4 mb-2 text-sm font-medium">Test it in a terminal</p>
      <pre className="my-0 rounded-md border bg-muted p-3 font-mono text-xs"><code ref={command}>{curl}</code></pre>
      <Button variant="outline" className="mt-2" onClick={copy(curl, 'command')}>Copy command</Button>
    </>
  )
}

function RevokeKey({ apiKey, onClose }: { apiKey: Key; onClose: Close }) {
  const client = useQueryClient()
  const cancel = useRef<HTMLButtonElement>(null)
  const once = useOnce()
  const revoke = useMutation<void, ApiError>({
    mutationFn: () => request(`/keys/${apiKey.id}/revoke`, { method: 'POST' }),
    // The row loses its button first, so the Dialog sends the focus to the heading.
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ['keys'] })
      onClose(`Key ${apiKey.name} revoked.`)
    },
  })
  return (
    <Dialog alert title="Revoke key" onClose={() => onClose()} initialFocus={cancel}>
      <p className="my-0">Revoke {apiKey.name}? Clients that use this key get 401 at once. You cannot undo this.</p>
      {revoke.error && <FieldError className="mt-4">{revoke.error.message}</FieldError>}
      <div className={ACTIONS}>
        <Button variant="outline" ref={cancel} onClick={() => onClose()}>Cancel</Button>
        <Button className="bg-garnet text-background hover:bg-garnet/85" disabled={revoke.isPending}
          onClick={() => once(() => revoke.mutateAsync())}>
          {revoke.isPending ? 'Revoking…' : 'Revoke key'}
        </Button>
      </div>
    </Dialog>
  )
}

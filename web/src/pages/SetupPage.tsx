import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleAlert } from 'lucide-react'
import { useEffect, useRef, useState, type SubmitEvent } from 'react'
import { setup, setupStatus, type ApiError } from '../api'
import { PRODUCT_NAME } from '../brand'
import { Alert } from '../components/ui/alert'
import { Button } from '../components/ui/button'
import { Checkbox } from '../components/ui/checkbox'
import { Field, FieldDescription, FieldError } from '../components/ui/field'
import { Input } from '../components/ui/input'
import { Label } from '../components/ui/label'
import { useOnce } from '../useOnce'
import { focusHeading, navigate } from '../useRoute'
import { AuthLayout } from './LoginPage'

// The tab keeps the token, so that a reload keeps the form. Storage can be blocked.
const TOKEN_KEY = 'pyscrap-setup-token'
function storage(action: (store: Storage) => string | null | void): string | null {
  try {
    return action(sessionStorage) ?? null
  } catch {
    return null
  }
}

function readToken(): string {
  const token = new URLSearchParams(location.search).get('token')
  if (token) storage((store) => store.setItem(TOKEN_KEY, token))
  return token || storage((store) => store.getItem(TOKEN_KEY)) || ''
}

function passwordProblem(password: string): string {
  if (password.length < 12) return 'The password is too short. Use 12 characters or more.'
  return password.trim() ? '' : 'Use a password that has characters other than spaces.'
}

export function SetupPage() {
  // Read the token one time. Then remove it from the address bar and the history.
  const [token] = useState(readToken)
  useEffect(() => history.replaceState(null, '', '/setup'), [])
  useEffect(focusHeading, [])
  const [password, setPassword] = useState('')
  const [shown, setShown] = useState(false)
  const [problem, setProblem] = useState('')
  const field = useRef<HTMLInputElement>(null)
  const client = useQueryClient()
  const once = useOnce()
  const check = useQuery({ queryKey: ['setup-token', token], queryFn: () => setupStatus(token) })
  const save = useMutation<void, ApiError>({
    mutationFn: () => setup(token, password),
    onSuccess: async () => {
      storage((store) => store.removeItem(TOKEN_KEY))
      await client.invalidateQueries({ queryKey: ['setup-status'] })
      navigate('/keys', true)
    },
    // The button is disabled during the request, so the focus goes back to the field.
    onError: () => field.current?.focus(),
  })
  function submit(event: SubmitEvent) {
    event.preventDefault()
    const text = passwordProblem(password)
    setProblem(text)
    if (!text) once(() => save.mutateAsync())
  }
  const linkError =
    check.data?.token_ok === false ? check.data.message
    : save.error?.field === 'token' ? save.error.message
    : check.error?.message
  const error = problem || save.error?.message
  const invalid = Boolean(problem) || save.error?.field === 'password'
  return (
    <AuthLayout title={`Set up ${PRODUCT_NAME}`} intro="Choose the owner password of this server.">
      {linkError ? (
        <Alert variant="destructive" role="alert">
          <CircleAlert aria-hidden="true" />
          {linkError}
        </Alert>
      ) : !check.data ? (
        <p className="my-0 text-muted-foreground">Loading…</p>
      ) : (
        <form className="my-0 flex flex-col gap-6" onSubmit={submit} noValidate>
          <Field>
            <Label htmlFor="password">Owner password</Label>
            <Input id="password" ref={field} type={shown ? 'text' : 'password'}
              autoComplete="new-password" value={password}
              onChange={(event) => setPassword(event.target.value)}
              aria-invalid={invalid || undefined}
              aria-describedby={error ? 'password-rule password-error' : 'password-rule'} />
            <FieldDescription id="password-rule">Use 12 to 1024 characters.</FieldDescription>
            {error && <FieldError id="password-error">{error}</FieldError>}
            <Label className="mt-1 font-normal pointer-coarse:min-h-11">
              <Checkbox checked={shown} onChange={(event) => setShown(event.target.checked)} />
              Show password
            </Label>
          </Field>
          <Button type="submit" disabled={save.isPending} className="h-10 w-full">Save password</Button>
        </form>
      )}
    </AuthLayout>
  )
}

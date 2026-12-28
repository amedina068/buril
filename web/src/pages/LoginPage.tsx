import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Info } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { login, type ApiError } from '../api'
import { PRODUCT_NAME } from '../brand'
import { Alert } from '../components/ui/alert'
import { Button } from '../components/ui/button'
import { Field, FieldError } from '../components/ui/field'
import { Input } from '../components/ui/input'
import { Label } from '../components/ui/label'
import { Wordmark } from '../components/Wordmark'
import { useOnce } from '../useOnce'
import { focusHeading, navigate, safeNext } from '../useRoute'

/** The README section with the reset steps. The browser can have no internet, so the hint also names the command. */
const RESET_STEPS = 'https://github.com/amedina068/buril#cli'

/** The page after the login. A next path of the login page itself goes to /keys. */
export function loginNext(): string {
  const next = safeNext(new URLSearchParams(location.search).get('next'))
  return new URL(next, location.origin).pathname === '/login' ? '/keys' : next
}

export function LoginPage() {
  const [password, setPassword] = useState('')
  const [expired] = useState(() => new URLSearchParams(location.search).get('reason') === 'expired')
  const field = useRef<HTMLInputElement>(null)
  const client = useQueryClient()
  const once = useOnce() // Each wrong password counts toward the lockout.
  useEffect(focusHeading, [])
  const enter = useMutation<void, ApiError>({
    mutationFn: () => login(password),
    onSuccess: () => {
      // The session is known now, so an old 401 of the probe does not show.
      client.setQueryData(['session'], true)
      navigate(loginNext(), true)
    },
    // The button is disabled during the request, so the focus goes back to the field.
    onError: () => field.current?.focus(),
  })
  return (
    <AuthLayout title={`Log in to ${PRODUCT_NAME}`} intro="Use the owner password of this server.">
      {expired && (
        <Alert role="status" className="mb-6">
          <Info aria-hidden="true" />
          Your session ended. Log in again.
        </Alert>
      )}
      <form
        className="flex flex-col gap-6"
        onSubmit={(event) => {
          event.preventDefault()
          once(() => enter.mutateAsync())
        }}
      >
        <Field>
          <Label htmlFor="password">Password</Label>
          <Input id="password" ref={field} type="password" autoComplete="current-password"
            value={password} onChange={(event) => setPassword(event.target.value)}
            aria-invalid={enter.error?.field === 'password' || undefined}
            aria-describedby={enter.error ? 'login-error' : undefined} />
          {enter.error && <FieldError id="login-error">{enter.error.message}</FieldError>}
        </Field>
        <Button type="submit" disabled={enter.isPending} className="h-10 w-full">Log in</Button>
      </form>
      <p className="mt-8 text-sm text-muted-foreground">
        Forgot the password? The person who runs the server can reset it with{' '}
        <code className="font-mono text-foreground">{PRODUCT_NAME} owner:reset</code>.{' '}
        <a href={RESET_STEPS} rel="noreferrer" className="underline underline-offset-2">Read the steps</a>.
      </p>
    </AuthLayout>
  )
}

/** The frame of the pages before the login: the mark, the title and one line that tells what to do. */
export function AuthLayout({ title, intro, children }: { title: string; intro: string; children: ReactNode }) {
  return (
    <main className="grid min-h-dvh place-items-center px-4 py-12">
      <div className="w-full max-w-sm">
        <Wordmark />
        <h1 className="mt-10 mb-2">{title}</h1>
        <p className="mb-8 text-muted-foreground">{intro}</p>
        {children}
      </div>
    </main>
  )
}

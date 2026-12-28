import { CircleAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'
import { ApiError } from '../api'
import { Alert } from './ui/alert'
import { Button } from './ui/button'
import { Card } from './ui/card'
import { Skeleton } from './ui/skeleton'

/** The state of a status message: ok for a success, error for a failure. */
export type Tone = 'ok' | 'error'

const DOT = 'before:me-2 before:inline-block before:size-2 before:rounded-full'
const TONES = { ok: `${DOT} before:bg-jade`, error: `${DOT} text-garnet before:bg-garnet` }

/**
 * The one live line of a page. A screen reader reads each new message. A message with a tone
 * has a dot in the state color, which a screen reader skips. A message with no tone is a note in muted ink.
 */
export function StatusLine({ tone, className, children }:
  { tone?: Tone | undefined; className?: string | undefined; children: ReactNode }) {
  return (
    <p role="status" className={cn('my-3 min-h-5 text-sm', tone ? TONES[tone] : 'text-muted-foreground', className)}>
      {children}
    </p>
  )
}

/** Three rows in the place of a list that loads. The status line says it in words. */
export function ListSkeleton() {
  return (
    <div aria-hidden="true" className="grid gap-3 rounded-xl border p-3">
      {[1, 2, 3].map((row) => <Skeleton key={row} className="h-8" />)}
    </div>
  )
}

/**
 * The error of a query, with Try again. It shows nothing when the query has no error. With what,
 * the text names the list that did not load.
 */
export function ListError({ what, query }: { what?: string; query: { error: Error | null; refetch: () => unknown } }) {
  // A refetch that got 401 keeps the list. The shell says that the session ended.
  return query.error && !(query.error instanceof ApiError && query.error.ended) && (
    <Alert variant="destructive" className="items-center">
      <CircleAlert aria-hidden="true" />
      <p role="alert" className="flex-1">{what && `Cannot load the ${what}. `}{query.error.message}</p>
      <Button variant="outline" className="h-8 text-foreground" onClick={() => query.refetch()}>Try again</Button>
    </Alert>
  )
}

/**
 * A list with no rows: a title, a line of help and an action. The title is a note, not a heading.
 * Thus a search for the page heading by a part of its name, as Playwright does, does not find it.
 */
export function EmptyState({ title, text, children }: { title?: string; text?: ReactNode; children?: ReactNode }) {
  return (
    <Card className="grid justify-items-center gap-2 py-12 text-center">
      {title && <p className="text-base font-semibold">{title}</p>}
      {text && <p className="mb-2 text-muted-foreground">{text}</p>}
      {children}
    </Card>
  )
}

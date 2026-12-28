import type { ReactNode } from 'react'
import { StatusLine, type Tone } from './States'

type Props = { title: string; subtitle: ReactNode; action?: ReactNode; status?: ReactNode; tone?: Tone | undefined }

/**
 * The title block of each page, so that a page change does not move the title or the content.
 * The content starts 44 px below the block. If the page gives a status, its live line fills that gap.
 */
export function PageHeader({ title, subtitle, action, status, tone }: Props) {
  return (
    <div data-slot="page-header" className={status === undefined ? 'mb-11' : ''}>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="mb-2">{title}</h1>
          <p className="text-muted-foreground">{subtitle}</p>
        </div>
        {action}
      </div>
      {status !== undefined && <StatusLine tone={tone} className="wrap-anywhere">{status}</StatusLine>}
    </div>
  )
}

import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

// A table box that scrolls on a narrow screen. A row can have no control,
// so the box takes the focus. Then a keyboard user can scroll it.
export function TableScroll({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  return (
    // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- axe rule scrollable-region-focusable
    <div className={cn('table-scroll', className)} role="region" aria-label={label} tabIndex={0}>{children}</div>
  )
}

import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

// The parts of the shadcn Table that the pages use. The rows are 44 px high. The last row has no
// line, because the frame of the table draws one.
const CELL = 'h-11 border-b px-3 align-middle [tr:last-child>&]:border-b-0'

export function Table({ className, ...props }: ComponentProps<'table'>) {
  return <table data-slot="table" className={cn('my-0 w-full text-sm', className)} {...props} />
}

/** A column head, or with scope="row" the head of a row. */
export function TableHead({ className, scope = 'col', ...props }: ComponentProps<'th'>) {
  const head = 'h-10 border-b px-3 text-start align-middle text-xs font-medium tracking-[0.06em] whitespace-nowrap text-muted-foreground uppercase'
  return <th data-slot="table-head" scope={scope} className={cn(scope === 'row' ? `${CELL} text-start font-medium` : head, className)} {...props} />
}

export function TableCell({ className, ...props }: ComponentProps<'td'>) {
  return <td data-slot="table-cell" className={cn(CELL, className)} {...props} />
}

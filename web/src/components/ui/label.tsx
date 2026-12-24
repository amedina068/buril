import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

/** The caller links the control: with htmlFor, or with the control inside the label. */
export function Label({ className, htmlFor, ...props }: ComponentProps<'label'>) {
  return (
    <label data-slot="label" htmlFor={htmlFor}
      className={cn('flex w-fit items-center gap-2 text-sm font-medium select-none', className)} {...props} />
  )
}

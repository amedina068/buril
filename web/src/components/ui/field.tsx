import { CircleAlert } from 'lucide-react'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

// The layout parts of the shadcn Field: a label, a control, a hint and an error, one under the other.
export function Field({ className, ...props }: ComponentProps<'div'>) {
  return <div data-slot="field" className={cn('flex flex-col gap-2', className)} {...props} />
}

export function FieldDescription({ className, ...props }: ComponentProps<'p'>) {
  return <p data-slot="field-description" className={cn('my-0 text-sm text-muted-foreground', className)} {...props} />
}

/** The error of a field. The text is the alert, so a screen reader reads it at once. The icon is decoration. */
export function FieldError({ className, children, ...props }: ComponentProps<'p'>) {
  return (
    <p role="alert" data-slot="field-error" className={cn('my-0 flex items-start gap-1.5 text-sm text-garnet', className)} {...props}>
      <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      {children}
    </p>
  )
}

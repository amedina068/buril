import { cva, type VariantProps } from 'class-variance-authority'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

// The shadcn Alert, markup only. The caller sets the role: status for a note, alert for an error.
const alertVariants = cva(
  'flex items-start gap-2.5 rounded-lg border bg-card px-4 py-3 text-sm [&>svg]:mt-0.5 [&>svg]:size-4 [&>svg]:shrink-0',
  {
    variants: { variant: { default: 'text-foreground', destructive: 'border-garnet/40 text-garnet' } },
    defaultVariants: { variant: 'default' },
  },
)

export function Alert({ className, variant, ...props }: ComponentProps<'div'> & VariantProps<typeof alertVariants>) {
  return <div data-slot="alert" className={cn(alertVariants({ variant }), className)} {...props} />
}

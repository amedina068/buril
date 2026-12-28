import { cva, type VariantProps } from 'class-variance-authority'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

// From the shadcn Badge. A state badge has a dot in its color and always a word, so the
// color is never the only signal.
const badgeVariants = cva(
  'inline-flex h-6 w-fit shrink-0 items-center gap-1.5 rounded-full border px-2.5 text-xs font-medium whitespace-nowrap',
  {
    variants: {
      variant: {
        outline: 'text-muted-foreground',
        jade: 'border-jade/40 text-jade before:size-1.5 before:rounded-full before:bg-current',
        amber: 'border-amber/40 text-amber before:size-1.5 before:rounded-full before:bg-current',
      },
    },
    defaultVariants: { variant: 'outline' },
  },
)

export function Badge({ className, variant, ...props }: ComponentProps<'span'> & VariantProps<typeof badgeVariants>) {
  return <span data-slot="badge" className={cn(badgeVariants({ variant }), className)} {...props} />
}

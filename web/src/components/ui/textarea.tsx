import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

// From the shadcn Textarea. The box grows with the text.
export function Textarea({ className, ...props }: ComponentProps<'textarea'>) {
  return (
    <textarea
      data-slot="textarea"
      className={cn(
        'field-sizing-content min-h-20 w-full rounded-md border border-input bg-card px-3 py-2 text-base transition-colors duration-120 placeholder:text-muted-foreground focus-visible:border-ring disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-garnet sm:text-sm',
        className,
      )}
      {...props}
    />
  )
}

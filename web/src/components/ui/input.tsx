import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

// From the shadcn Input, on a native input. Below 640 px the text is 16 px, so iOS does not zoom.
export function Input({ className, ...props }: ComponentProps<'input'>) {
  return (
    <input
      data-slot="input"
      className={cn(
        'h-10 w-full min-w-0 rounded-md border border-input bg-card px-3 text-base transition-colors duration-120 placeholder:text-muted-foreground focus-visible:border-ring disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-garnet sm:text-sm pointer-coarse:min-h-11',
        className,
      )}
      {...props}
    />
  )
}

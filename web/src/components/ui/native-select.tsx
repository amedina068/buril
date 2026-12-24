import { ChevronDown } from 'lucide-react'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

// From the shadcn NativeSelect: a native select, so no popup code and the phone picker. The
// className goes to the wrapper, which sets the width.
export function NativeSelect({ className, ...props }: ComponentProps<'select'>) {
  return (
    <span data-slot="native-select-wrapper" className={cn('relative inline-block w-fit', className)}>
      <select
        data-slot="native-select"
        className="h-10 w-full min-w-0 cursor-pointer appearance-none rounded-md border border-input bg-card ps-3 pe-9 text-base transition-colors duration-120 focus-visible:border-ring disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-garnet sm:text-sm pointer-coarse:min-h-11"
        {...props}
      />
      <ChevronDown aria-hidden="true"
        className="pointer-events-none absolute end-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
    </span>
  )
}

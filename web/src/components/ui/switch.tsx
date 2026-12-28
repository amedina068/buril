import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

// A native checkbox with role="switch" in the shape of the shadcn Switch: no JS package. The
// thumb is a span over the track. In forced-colors mode the thumb keeps a system color.
export function Switch({ className, ...props }: Omit<ComponentProps<'input'>, 'type' | 'role'>) {
  return (
    <span className="inline-grid shrink-0 place-items-center">
      <input
        type="checkbox"
        role="switch"
        data-slot="switch"
        className={cn(
          'peer col-start-1 row-start-1 h-5 w-9 cursor-pointer appearance-none rounded-full border border-input bg-card transition-colors duration-120 checked:border-primary checked:bg-primary disabled:cursor-not-allowed disabled:opacity-50',
          className,
        )}
        {...props}
      />
      <span aria-hidden="true"
        className="pointer-events-none col-start-1 row-start-1 size-3.5 -translate-x-2 rounded-full bg-muted-foreground transition-transform duration-120 peer-checked:translate-x-2 peer-checked:bg-primary-foreground forced-colors:bg-[CanvasText]" />
    </span>
  )
}

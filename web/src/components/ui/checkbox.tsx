import { Check } from 'lucide-react'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

// A native checkbox in the Hallmark style: no JS package. The check is an icon over the box.
export function Checkbox({ className, ...props }: Omit<ComponentProps<'input'>, 'type'>) {
  return (
    <span className="inline-grid size-4 shrink-0 place-items-center pointer-coarse:size-5">
      <input
        type="checkbox"
        data-slot="checkbox"
        className={cn(
          'peer col-start-1 row-start-1 size-full cursor-pointer appearance-none rounded-[4px] border border-input bg-card transition-colors duration-120 checked:border-primary checked:bg-primary disabled:cursor-not-allowed disabled:opacity-50',
          className,
        )}
        {...props}
      />
      <Check aria-hidden="true" strokeWidth={3}
        className="pointer-events-none invisible col-start-1 row-start-1 size-3 text-primary-foreground peer-checked:visible pointer-coarse:size-3.5" />
    </span>
  )
}

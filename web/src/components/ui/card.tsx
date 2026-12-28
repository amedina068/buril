import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

// The frame of the shadcn Card: a hairline border, no shadow.
export function Card({ className, ...props }: ComponentProps<'div'>) {
  return <div data-slot="card" className={cn('rounded-xl border bg-card p-4 text-sm', className)} {...props} />
}

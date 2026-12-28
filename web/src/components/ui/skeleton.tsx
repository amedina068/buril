import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

// The shadcn Skeleton: a muted block in the place of content that loads.
export function Skeleton({ className, ...props }: ComponentProps<'div'>) {
  return <div data-slot="skeleton" className={cn('animate-pulse rounded-md bg-muted', className)} {...props} />
}

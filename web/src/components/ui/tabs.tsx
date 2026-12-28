import { Tabs as TabsPrimitive } from '@base-ui/react/tabs'
import { cn } from '@/lib/utils'

// From the shadcn Tabs on Base UI, with no Indicator: its renderBeforeHydration option writes an
// inline script, which the CSP blocks. The focus is the global outline. Each panel stays in the
// DOM when it is hidden, so a change of tab does not render a large body again.
type Class = { className?: string }

export function Tabs({ className, ...props }: Omit<TabsPrimitive.Root.Props, 'className'> & Class) {
  return <TabsPrimitive.Root data-slot="tabs" className={cn('flex flex-col', className)} {...props} />
}

export function TabsList({ className, ...props }: Omit<TabsPrimitive.List.Props, 'className'> & Class) {
  return (
    <TabsPrimitive.List data-slot="tabs-list"
      className={cn('inline-flex w-fit items-center rounded-lg bg-muted p-0.5 text-muted-foreground', className)}
      {...props} />
  )
}

export function TabsTrigger({ className, ...props }: Omit<TabsPrimitive.Tab.Props, 'className'> & Class) {
  return (
    <TabsPrimitive.Tab data-slot="tabs-trigger"
      className={cn('inline-flex h-7 cursor-pointer items-center rounded-md px-3 text-sm font-medium transition-colors duration-120 hover:text-foreground data-active:bg-card data-active:text-foreground data-active:shadow-xs pointer-coarse:h-10', className)}
      {...props} />
  )
}

export function TabsContent({ className, ...props }: Omit<TabsPrimitive.Panel.Props, 'className'> & Class) {
  return <TabsPrimitive.Panel data-slot="tabs-content" keepMounted className={cn('min-w-0', className)} {...props} />
}

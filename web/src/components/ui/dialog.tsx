import { Dialog as DialogPrimitive } from '@base-ui/react/dialog'
import { cn } from '@/lib/utils'

// From the shadcn base-nova Dialog. The popup uses the global focus outline, not a ring. It
// scrolls inside when it is taller than the screen. Only a dialog has a shadow.
export const BACKDROP = 'fixed inset-0 z-50 bg-black/40 duration-150 dark:bg-black/60 data-open:animate-in data-open:fade-in-0 data-closed:animate-out data-closed:fade-out-0'
export const POPUP = 'fixed top-1/2 left-1/2 z-50 max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] -translate-1/2 overflow-y-auto rounded-lg border bg-card p-6 text-foreground shadow-[0_24px_48px_-16px_rgb(28_20_10/0.25)] duration-150 ease-out data-open:animate-in data-open:fade-in-0 data-open:zoom-in-[0.98] data-closed:animate-out data-closed:fade-out-0 data-closed:zoom-out-[0.98]'
export const TITLE = 'mt-0 mb-4 text-xl leading-7 font-semibold'

export function Dialog(props: DialogPrimitive.Root.Props) {
  return <DialogPrimitive.Root data-slot="dialog" {...props} />
}

export function DialogContent({ className, ...props }: DialogPrimitive.Popup.Props) {
  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Backdrop className={BACKDROP} />
      <DialogPrimitive.Popup data-slot="dialog-content" aria-modal="true" className={cn(POPUP, 'max-w-lg', className)} {...props} />
    </DialogPrimitive.Portal>
  )
}

export function DialogTitle({ className, ...props }: DialogPrimitive.Title.Props) {
  return <DialogPrimitive.Title data-slot="dialog-title" className={cn(TITLE, className)} {...props} />
}

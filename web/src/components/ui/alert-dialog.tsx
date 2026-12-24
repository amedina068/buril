import { AlertDialog as AlertDialogPrimitive } from '@base-ui/react/alert-dialog'
import { cn } from '@/lib/utils'
import { BACKDROP, POPUP, TITLE } from './dialog'

// From the shadcn base-nova AlertDialog, with the same frame as the Dialog. A click outside
// does not close it.
export function AlertDialog(props: AlertDialogPrimitive.Root.Props) {
  return <AlertDialogPrimitive.Root data-slot="alert-dialog" {...props} />
}

export function AlertDialogContent({ className, ...props }: AlertDialogPrimitive.Popup.Props) {
  return (
    <AlertDialogPrimitive.Portal>
      <AlertDialogPrimitive.Backdrop className={BACKDROP} />
      <AlertDialogPrimitive.Popup data-slot="alert-dialog-content" aria-modal="true" className={cn(POPUP, 'max-w-md', className)} {...props} />
    </AlertDialogPrimitive.Portal>
  )
}

export function AlertDialogTitle({ className, ...props }: AlertDialogPrimitive.Title.Props) {
  return <AlertDialogPrimitive.Title data-slot="alert-dialog-title" className={cn(TITLE, className)} {...props} />
}

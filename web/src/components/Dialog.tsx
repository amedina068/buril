import { useEffect, useState, type ReactNode, type RefObject } from 'react'
import { focusHeading } from '../useRoute'
import { AlertDialog, AlertDialogContent, AlertDialogTitle } from './ui/alert-dialog'
import { Dialog as Root, DialogContent, DialogTitle } from './ui/dialog'

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), ' +
  'textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

/** Close a dialog. A message goes to the status line. */
export type Close = (message?: string) => void

type Props = {
  title: string
  onClose: () => void
  children?: ReactNode
  /** The element to focus first. The default is the first focusable element, else the box. */
  initialFocus?: RefObject<HTMLElement | null>
  /** With false, Escape and a click outside do not close the dialog. Only its buttons can. */
  dismissible?: boolean
  /** A confirm before a destructive action. A click outside does not close it. */
  alert?: boolean
}

/**
 * A modal dialog on Base UI. The page behind it is inert, Tab stays inside, and Escape closes
 * only the top dialog. The parent removes the dialog to close it. Then the focus goes back to
 * the trigger.
 */
export function Dialog({ title, onClose, children, initialFocus, dismissible = true, alert = false }: Props) {
  const [trigger] = useState(() => document.activeElement as HTMLElement | null)
  // A removed trigger, for example the row of a revoked key, cannot take the focus back.
  useEffect(() => () => {
    if (trigger?.isConnected && trigger !== document.body) trigger.focus()
    else focusHeading()
  }, [trigger])
  // Base UI moves the focus one frame later. Thus a key press in that frame goes to the page,
  // and a focus change in that frame is lost. This ref moves the focus when the box mounts.
  // It must not change, else each render moves the focus again.
  const [focusFirst] = useState(() => (box: HTMLElement | null) => {
    if (box) (initialFocus?.current ?? box.querySelector<HTMLElement>(FOCUSABLE) ?? box).focus()
  })
  const [Box, Content, Title] = alert
    ? [AlertDialog, AlertDialogContent, AlertDialogTitle]
    : [Root, DialogContent, DialogTitle]
  return (
    <Box
      open
      onOpenChange={(open) => {
        if (!open && dismissible) onClose()
      }}
    >
      <Content ref={focusFirst} initialFocus={false} finalFocus={false}>
        <Title>{title}</Title>
        {children}
      </Content>
    </Box>
  )
}

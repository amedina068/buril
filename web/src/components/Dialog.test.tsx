import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { useRef, useState, type ReactNode } from 'react'
import { expect, test } from 'vitest'
import { expectNoStyleElements } from '../testing'
import { Dialog } from './Dialog'

type DemoProps = { name: string; keep?: boolean; dismissible?: boolean; alert?: boolean; children?: ReactNode }

/** A button that opens a dialog. With keep false, closing the dialog removes the button. */
function Demo({ name, keep = true, dismissible = true, alert = false, children }: DemoProps) {
  const [open, setOpen] = useState(false)
  const [gone, setGone] = useState(false)
  const cancel = useRef<HTMLButtonElement>(null)
  const close = () => {
    setOpen(false)
    setGone(!keep)
  }
  return (
    <>
      {!gone && <button type="button" onClick={() => setOpen(true)}>{name}</button>}
      {open && (
        <Dialog title={name} onClose={close} dismissible={dismissible} alert={alert} {...(children ? { initialFocus: cancel } : {})}>
          {children}
          {children && <button type="button" ref={cancel} onClick={close}>Cancel</button>}
        </Dialog>
      )}
    </>
  )
}

function open(name: string, role = 'dialog') {
  const trigger = screen.getByRole('button', { name })
  trigger.focus()
  fireEvent.click(trigger)
  return { trigger, dialog: screen.getByRole(role, { name }) }
}

const escape = () => fireEvent.keyDown(document.activeElement ?? document.body, { key: 'Escape' })
/** Base UI puts a focus guard before and after the box. A Tab out of the box lands on a guard. */
const guards = () => [...document.querySelectorAll<HTMLElement>('[data-base-ui-focus-guard]')]

test('the dialog is modal, traps Tab, closes on Esc, and returns the focus to the trigger', async () => {
  render(<main><h1>Keys</h1><Demo name="Revoke key"><button type="button">Revoke</button></Demo></main>)
  const { trigger, dialog } = open('Revoke key')
  expect(dialog.getAttribute('aria-modal')).toBe('true')
  expect(screen.getByRole('main', { hidden: true }).closest('[aria-hidden="true"]')).not.toBeNull()
  expectNoStyleElements()
  const [first, last] = within(dialog).getAllByRole('button') as [HTMLElement, HTMLElement]
  expect(document.activeElement).toBe(last)
  guards().at(-1)?.focus()
  await waitFor(() => expect(document.activeElement).toBe(first))
  guards()[0]?.focus()
  await waitFor(() => expect(document.activeElement).toBe(last))
  escape()
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(document.activeElement).toBe(trigger)
})

test('Esc closes only the top dialog', () => {
  render(<Demo name="Outer"><Demo name="Inner" /></Demo>)
  open('Outer')
  const { trigger } = open('Inner')
  escape()
  expect(screen.queryByRole('dialog', { name: 'Inner' })).toBeNull()
  expect(screen.getByRole('dialog', { name: 'Outer' })).toBeTruthy()
  expect(document.activeElement).toBe(trigger)
})

test('with nothing to focus, the box gets focus, then the heading if the trigger is gone', () => {
  render(<main><h1>Keys</h1><Demo name="Delete" keep={false} /></main>)
  const { dialog } = open('Delete')
  expect(document.activeElement).toBe(dialog)
  escape()
  expect(document.activeElement).toBe(screen.getByRole('heading', { name: 'Keys' }))
})

const pause = () => new Promise((done) => setTimeout(done, 50))

test.each([
  { props: {}, role: 'dialog', closes: true },
  { props: { dismissible: false }, role: 'dialog', closes: false },
  { props: { alert: true }, role: 'alertdialog', closes: false },
])('a click outside a $role with $props closes it: $closes', async ({ props, role, closes }) => {
  render(<Demo name="Your new key" {...props} />)
  open('Your new key', role)
  await pause() // Base UI ignores a press in the frame that opens the dialog.
  const outside = document.querySelector<HTMLElement>('[data-base-ui-portal] [role="presentation"]')
  for (const event of ['pointerDown', 'mouseDown', 'pointerUp', 'mouseUp', 'click'] as const) fireEvent[event](outside!)
  await pause()
  expect(screen.queryByRole(role) === null).toBe(closes)
})

test('Esc does not close a dialog with dismissible false', () => {
  render(<Demo name="Your new key" dismissible={false} />)
  open('Your new key')
  escape()
  expect(screen.getByRole('dialog', { name: 'Your new key' })).toBeTruthy()
})

test('expectNoStyleElements fails on a style element, which the CSP blocks', () => {
  render(<style>{'p { color: red }'}</style>)
  expect(expectNoStyleElements).toThrow('style element')
})

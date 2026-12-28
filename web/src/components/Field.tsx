import type { InputHTMLAttributes } from 'react'
import { FieldDescription, FieldError, Field as FieldPart } from './ui/field'
import { Input } from './ui/input'
import { Label } from './ui/label'

type Props = InputHTMLAttributes<HTMLInputElement> & {
  prefix: string; name: string; label: string; hint?: string | undefined
  error: { field: string; message: string } | null
}

/** A labelled input with the id prefix-name. The error of this field shows under it and marks it invalid. */
export function Field({ prefix, name, label, hint, error, ...input }: Props) {
  const id = `${prefix}-${name}`
  const bad = error?.field === name
  const described = [hint && `${id}-hint`, bad && `${id}-error`].filter(Boolean).join(' ')
  return (
    // Only the dialogs use this part. The margins of two fields collapse to one gap.
    <FieldPart className="my-4">
      <Label htmlFor={id}>{label}</Label>
      <Input id={id} name={name} aria-invalid={bad || undefined} aria-describedby={described || undefined}
        {...input} />
      {hint && <FieldDescription id={`${id}-hint`}>{hint}</FieldDescription>}
      {/* The space keeps the hint and the error two sentences in the text of the field. */}
      {bad && <>{' '}<FieldError id={`${id}-error`}>{error.message}</FieldError></>}
    </FieldPart>
  )
}

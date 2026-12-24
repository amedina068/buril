import { PRODUCT_NAME } from '@/brand'

/** The hallmark: the first letter of the name in a brass frame, then the name. The favicon is the same mark. */
export function Wordmark() {
  return (
    <span className="flex items-center gap-2.5 font-display text-2xl leading-none">
      <span aria-hidden="true" className="grid size-7 place-items-center rounded-md border border-gold text-xl text-gold-ink">
        {PRODUCT_NAME.charAt(0).toUpperCase()}
      </span>
      {PRODUCT_NAME}
    </span>
  )
}

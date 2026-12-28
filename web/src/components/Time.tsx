/**
 * A UTC timestamp of the API in local time. The tooltip shows the UTC time. Keyboard, touch and
 * screen reader users cannot open a tooltip, so the UTC time is also in hidden text.
 */
export function Time({ iso }: { iso: string }) {
  const utc = iso.replace('T', ' ').replace('Z', ' UTC')
  return (
    // The hidden text is positioned in this element. Else it can get out of a scroll box and widen the page.
    <time dateTime={iso} title={utc} className="relative">
      {new Date(iso).toLocaleString()}<span className="sr-only"> ({utc})</span>
    </time>
  )
}

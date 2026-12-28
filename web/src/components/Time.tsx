// The format of toLocaleString(), with the short name of the time zone, for example "CST" or "GMT+5:30".
const FORMAT = new Intl.DateTimeFormat(undefined, { year: 'numeric', month: 'numeric', day: 'numeric',
  hour: 'numeric', minute: 'numeric', second: 'numeric', timeZoneName: 'short' })

/**
 * A UTC timestamp of the API in local time, with the short name of the local time zone. The tooltip shows
 * the UTC time. Keyboard, touch and screen reader users cannot open a tooltip, so the UTC time is also in
 * hidden text.
 */
export function Time({ iso }: { iso: string }) {
  const utc = iso.replace('T', ' ').replace('Z', ' UTC')
  const parts = FORMAT.formatToParts(new Date(iso))
  const zone = parts.find((part) => part.type === 'timeZoneName')?.value
  const local = parts.filter((part) => part.type !== 'timeZoneName').map((part) => part.value).join('').trim()
  return (
    // The hidden text is positioned in this element. Else it can get out of a scroll box and widen the page.
    // On a narrow card, the zone can go to the next line. In a table cell, the time stays on one line.
    <time dateTime={iso} title={utc} className="relative whitespace-normal in-[td]:whitespace-nowrap">
      <span className="whitespace-nowrap">{local}</span> <span className="whitespace-nowrap">{zone}</span>
      <span className="sr-only"> ({utc})</span>
    </time>
  )
}

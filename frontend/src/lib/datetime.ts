// All scheduling is Pacific time. These formatters always render in
// America/Los_Angeles regardless of the viewer's own browser timezone, and
// let the ICU database resolve PST vs PDT correctly for the given date.
const PACIFIC_TZ = 'America/Los_Angeles'

export function formatPacific(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (isNaN(d.getTime())) return '—'
  return d.toLocaleString('en-US', {
    timeZone: PACIFIC_TZ,
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  })
}

export function formatSlotRange(startIso: string, endIso: string): string {
  const start = new Date(startIso)
  const end = new Date(endIso)
  if (isNaN(start.getTime()) || isNaN(end.getTime())) return '—'

  const dateFmt = new Intl.DateTimeFormat('en-US', {
    timeZone: PACIFIC_TZ,
    weekday: 'long',
    month: 'long',
    day: 'numeric',
    year: 'numeric',
  })
  const timeFmt = new Intl.DateTimeFormat('en-US', {
    timeZone: PACIFIC_TZ,
    hour: 'numeric',
    minute: '2-digit',
  })
  const tzFmt = new Intl.DateTimeFormat('en-US', { timeZone: PACIFIC_TZ, timeZoneName: 'short' })
  const tzName = tzFmt.formatToParts(start).find((p) => p.type === 'timeZoneName')?.value ?? ''

  return `${dateFmt.format(start)}, ${timeFmt.format(start)} – ${timeFmt.format(end)} ${tzName}`
}

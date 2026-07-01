import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Application, CalendarStatus, Round, ScheduledSlotRow } from '../types'
import { formatSlotRange } from '../lib/datetime'

export default function Scheduling() {
  const [status, setStatus] = useState<CalendarStatus | null>(null)
  const [apps, setApps] = useState<Application[]>([])
  const [appId, setAppId] = useState<number | ''>('')
  const [appRounds, setAppRounds] = useState<Round[]>([])
  const [slotMinutes, setSlotMinutes] = useState(30)
  const [days, setDays] = useState(7)
  const [count, setCount] = useState(3)

  const [rows, setRows] = useState<ScheduledSlotRow[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [roundChoice, setRoundChoice] = useState<Record<number, string>>({})

  const loadSlots = () => {
    Promise.all([api.listSlots('pending'), api.listSlots('confirmed')])
      .then(([pending, confirmed]) =>
        setRows(
          [...(pending ?? []), ...(confirmed ?? [])].sort((a, b) =>
            a.start_at.localeCompare(b.start_at),
          ),
        ),
      )
      .catch((e) => setError(e instanceof Error ? e.message : 'Could not load slots.'))
  }

  const refreshStatus = () => {
    api.calendarStatus().then(setStatus).catch(() => setStatus(null))
  }

  useEffect(() => {
    refreshStatus()
    api.listApplications().then((a) => {
      setApps(a)
      if (a.length) setAppId(a[0].id)
    })
    loadSlots()
  }, [])

  useEffect(() => {
    if (appId === '') {
      setAppRounds([])
      return
    }
    api.getApplication(appId).then((a) => setAppRounds(a.rounds))
  }, [appId])

  const authorize = async () => {
    try {
      const { auth_url } = await api.calendarAuthUrl()
      window.open(auth_url, '_blank')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not start authorization.')
    }
  }

  const generate = async () => {
    if (appId === '') return
    setBusy(true)
    setError('')
    setMessage('')
    try {
      await api.proposeSlots(appId, slotMinutes, days, count)
      loadSlots()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not generate proposals.')
      // A calendar call can fail because the token just got invalidated
      // server-side (e.g. a scope change forced re-auth) — re-check status so
      // the Authorize banner appears instead of silently staying stale.
      refreshStatus()
    } finally {
      setBusy(false)
    }
  }

  const confirm = async (row: ScheduledSlotRow) => {
    setError('')
    setMessage('')
    try {
      const choice = roundChoice[row.id]
      await api.confirmSlot(row.id, choice ? { round_id: Number(choice) } : {})
      setMessage(
        `Confirmed ${formatSlotRange(row.start_at, row.end_at)} for ${row.company} — event created on your calendar.`,
      )
      loadSlots()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not confirm slot.')
      refreshStatus()
    }
  }

  const discard = async (row: ScheduledSlotRow) => {
    setError('')
    try {
      await api.discardSlot(row.id)
      loadSlots()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not discard slot.')
    }
  }

  const copyPendingForSelected = () => {
    const pending = rows.filter((r) => r.status === 'pending' && r.application_id === appId)
    const text = pending
      .map((r) => `- ${r.company} — ${formatSlotRange(r.start_at, r.end_at)}`)
      .join('\n')
    navigator.clipboard?.writeText(text)
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Scheduling</h1>

      {status && !status.configured && (
        <div className="bg-yellow-50 border border-yellow-300 text-yellow-900 p-3 rounded mb-4 text-sm">
          Google Calendar is not configured. Set <code>GOOGLE_CLIENT_ID</code> and{' '}
          <code>GOOGLE_CLIENT_SECRET</code> in <code>backend/.env</code> to enable scheduling.
        </div>
      )}
      {status && status.configured && !status.authorized && (
        <div className="bg-blue-50 border border-blue-300 text-blue-900 p-3 rounded mb-4 text-sm flex items-center justify-between">
          <span>Google Calendar is configured but not yet authorized.</span>
          <button onClick={authorize} className="bg-blue-600 text-white px-3 py-1.5 rounded hover:bg-blue-700">
            Authorize
          </button>
        </div>
      )}

      {error && <p className="text-red-600 mb-3">{error}</p>}
      {message && <p className="text-green-700 mb-3">{message}</p>}

      <div className="bg-white p-6 rounded shadow space-y-4 mb-6">
        <div className="grid grid-cols-2 gap-4">
          <label className="block">
            <span className="block text-sm font-medium mb-1">Application</span>
            <select
              className="input"
              value={appId}
              onChange={(e) => setAppId(e.target.value ? Number(e.target.value) : '')}
            >
              {apps.length === 0 && <option value="">No applications</option>}
              {apps.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.company} — {a.position_title}
                </option>
              ))}
            </select>
          </label>
          <div className="grid grid-cols-3 gap-2">
            <label className="block">
              <span className="block text-sm font-medium mb-1">Length (min)</span>
              <input
                type="number"
                className="input"
                value={slotMinutes}
                onChange={(e) => setSlotMinutes(Number(e.target.value))}
              />
            </label>
            <label
              className="block"
              title="Number of calendar days to search for open slots, starting tomorrow."
            >
              <span className="block text-sm font-medium mb-1">Look ahead (days)</span>
              <input
                type="number"
                className="input"
                value={days}
                onChange={(e) => setDays(Number(e.target.value))}
              />
            </label>
            <label className="block">
              <span className="block text-sm font-medium mb-1"># Slots</span>
              <input
                type="number"
                className="input"
                value={count}
                onChange={(e) => setCount(Number(e.target.value))}
              />
            </label>
          </div>
        </div>

        <div className="flex gap-3 items-center">
          <button
            onClick={generate}
            disabled={busy || appId === ''}
            className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700 disabled:opacity-50"
          >
            {busy ? 'Generating…' : 'Generate proposals'}
          </button>
          <button onClick={copyPendingForSelected} className="text-blue-600 text-sm hover:underline">
            Copy pending slots for selected application
          </button>
        </div>
      </div>

      <div className="bg-white rounded shadow overflow-hidden">
        <div className="px-6 py-3 border-b">
          <h2 className="font-semibold">Proposed &amp; confirmed times (all applications)</h2>
        </div>
        {rows.length === 0 ? (
          <p className="text-gray-500 p-6">No proposed or confirmed times yet.</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-gray-100 text-left text-gray-600">
              <tr>
                <th className="px-4 py-2">Company</th>
                <th className="px-4 py-2">Position</th>
                <th className="px-4 py-2">Time (Pacific)</th>
                <th className="px-4 py-2">Status</th>
                <th className="px-4 py-2">Round</th>
                <th className="px-4 py-2"></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-t">
                  <td className="px-4 py-2">{r.company}</td>
                  <td className="px-4 py-2">{r.position_title}</td>
                  <td className="px-4 py-2">{formatSlotRange(r.start_at, r.end_at)}</td>
                  <td className="px-4 py-2 capitalize">{r.status}</td>
                  <td className="px-4 py-2">
                    {r.status === 'pending' ? (
                      <select
                        className="input text-xs"
                        value={roundChoice[r.id] ?? ''}
                        onChange={(e) => setRoundChoice((m) => ({ ...m, [r.id]: e.target.value }))}
                      >
                        <option value="">+ New round</option>
                        {r.application_id === appId &&
                          appRounds.map((rd) => (
                            <option key={rd.id} value={rd.id}>
                              Phase {rd.phase_number}
                              {rd.round_type ? ` — ${rd.round_type}` : ''}
                            </option>
                          ))}
                      </select>
                    ) : (
                      '—'
                    )}
                  </td>
                  <td className="px-4 py-2 text-right space-x-3">
                    {r.status === 'pending' && (
                      <>
                        <button
                          onClick={() => confirm(r)}
                          className="bg-gray-800 text-white px-3 py-1 rounded text-xs hover:bg-gray-900"
                        >
                          Confirm
                        </button>
                        <button onClick={() => discard(r)} className="text-red-600 text-xs hover:underline">
                          Discard
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}

import { useEffect, useState } from 'react'
import { api } from '../api'
import type { BlackoutDate, Settings as SettingsType } from '../types'

export default function Settings() {
  const [settings, setSettings] = useState<SettingsType | null>(null)
  const [workStart, setWorkStart] = useState('9')
  const [workEnd, setWorkEnd] = useState('18')
  const [savingHours, setSavingHours] = useState(false)

  const [blackouts, setBlackouts] = useState<BlackoutDate[]>([])
  const [newDate, setNewDate] = useState('')
  const [newLabel, setNewLabel] = useState('')

  const [error, setError] = useState('')

  const loadSettings = () =>
    api.getSettings().then((s) => {
      setSettings(s)
      setWorkStart(String(s.work_start_hour))
      setWorkEnd(String(s.work_end_hour))
    })

  const loadBlackouts = () => api.listBlackoutDates().then(setBlackouts)

  useEffect(() => {
    loadSettings().catch((e) => setError(e.message))
    loadBlackouts().catch((e) => setError(e.message))
  }, [])

  const saveHours = async () => {
    setSavingHours(true)
    setError('')
    try {
      const updated = await api.updateSettings({
        work_start_hour: Number(workStart),
        work_end_hour: Number(workEnd),
      })
      setSettings(updated)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Save failed.')
    } finally {
      setSavingHours(false)
    }
  }

  const addBlackout = async () => {
    if (!newDate) return
    setError('')
    try {
      await api.addBlackoutDate(newDate, newLabel || undefined)
      setNewDate('')
      setNewLabel('')
      await loadBlackouts()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not add date.')
    }
  }

  const removeBlackout = async (id: number) => {
    setError('')
    try {
      await api.deleteBlackoutDate(id)
      setBlackouts((b) => b.filter((x) => x.id !== id))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not remove date.')
    }
  }

  if (!settings) return <p className="text-gray-500">Loading…</p>

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Settings</h1>
      {error && <p className="text-red-600">{error}</p>}

      <div className="bg-white p-6 rounded shadow space-y-4">
        <h2 className="text-lg font-semibold">Scheduling window</h2>
        <p className="text-sm text-gray-500">
          Proposed interview slots are only generated within this window (Pacific time),
          on weekdays, starting tomorrow.
        </p>
        <div className="flex gap-4 items-end">
          <label className="block">
            <span className="block text-sm font-medium mb-1">Start hour (0–23)</span>
            <input
              type="number"
              min={0}
              max={23}
              className="input w-24"
              value={workStart}
              onChange={(e) => setWorkStart(e.target.value)}
            />
          </label>
          <label className="block">
            <span className="block text-sm font-medium mb-1">End hour (0–23)</span>
            <input
              type="number"
              min={0}
              max={23}
              className="input w-24"
              value={workEnd}
              onChange={(e) => setWorkEnd(e.target.value)}
            />
          </label>
          <button
            onClick={saveHours}
            disabled={savingHours}
            className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700 disabled:opacity-50"
          >
            {savingHours ? 'Saving…' : 'Save'}
          </button>
        </div>
      </div>

      <div className="bg-white p-6 rounded shadow space-y-4">
        <h2 className="text-lg font-semibold">Blackout dates</h2>
        <p className="text-sm text-gray-500">
          Full days excluded from scheduling proposals (holidays, PTO, etc.).
        </p>
        {blackouts.length === 0 ? (
          <p className="text-gray-500 text-sm">No blackout dates set.</p>
        ) : (
          <ul className="space-y-1">
            {blackouts.map((b) => (
              <li
                key={b.id}
                className="flex items-center justify-between border rounded px-3 py-2 text-sm"
              >
                <span>
                  {b.date}
                  {b.label ? ` — ${b.label}` : ''}
                </span>
                <button onClick={() => removeBlackout(b.id)} className="text-red-600 hover:underline">
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="flex gap-2 items-end">
          <label className="block">
            <span className="block text-sm font-medium mb-1">Date</span>
            <input
              type="date"
              className="input"
              value={newDate}
              onChange={(e) => setNewDate(e.target.value)}
            />
          </label>
          <label className="block flex-1">
            <span className="block text-sm font-medium mb-1">Label (optional)</span>
            <input className="input" value={newLabel} onChange={(e) => setNewLabel(e.target.value)} />
          </label>
          <button onClick={addBlackout} className="bg-gray-800 text-white px-3 py-2 rounded hover:bg-gray-900">
            Add
          </button>
        </div>
      </div>
    </div>
  )
}

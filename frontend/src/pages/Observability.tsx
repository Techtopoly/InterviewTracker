import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import type { ApplicationStats } from '../types'

const PRESETS = [7, 14, 30, 90]
const VISIBLE_WITHOUT_SCROLL = 10

export default function Observability() {
  const [days, setDays] = useState(7)
  const [stats, setStats] = useState<ApplicationStats | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    setLoading(true)
    setError('')
    api
      .getApplicationStats(days)
      .then(setStats)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [days])

  const maxCount = stats ? Math.max(1, ...stats.daily_counts.map((d) => d.count)) : 1
  const needsScroll = (stats?.daily_counts.length ?? 0) > VISIBLE_WITHOUT_SCROLL
  const scrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (needsScroll && scrollRef.current) {
      scrollRef.current.scrollLeft = scrollRef.current.scrollWidth
    }
  }, [needsScroll, stats])

  return (
    <div>
      <div className="flex items-center justify-between mb-4 gap-4">
        <h1 className="text-2xl font-bold">Observability</h1>
        <div className="flex items-center gap-3">
          <div className="flex gap-1">
            {PRESETS.map((p) => (
              <button
                key={p}
                onClick={() => setDays(p)}
                className={`px-2 py-1 rounded text-sm border ${
                  days === p ? 'bg-blue-600 text-white border-blue-600' : 'bg-white hover:bg-gray-50'
                }`}
              >
                {p}d
              </button>
            ))}
          </div>
          <label className="text-sm flex items-center gap-2">
            Custom range (days):
            <input
              type="number"
              min={1}
              max={365}
              className="border rounded px-2 py-1 w-20"
              value={days}
              onChange={(e) => {
                const v = parseInt(e.target.value, 10)
                if (!isNaN(v) && v >= 1 && v <= 365) setDays(v)
              }}
            />
          </label>
        </div>
      </div>

      {error && <p className="text-red-600 mb-3">{error}</p>}
      {loading ? (
        <p className="text-gray-500">Loading…</p>
      ) : !stats ? null : (
        <div className="flex flex-col gap-6">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <StatCard label="Total Applications" value={stats.total_count} />
            <StatCard label="Avg / Day" value={stats.avg_per_day} />
            <StatCard label="Range" value={`${stats.start_date} → ${stats.end_date}`} small />
            <StatCard label="ATS Scores Available" value={stats.ats_count} />
          </div>

          <div className="grid grid-cols-3 gap-4">
            <StatCard label="ATS Min" value={stats.ats_min ?? '—'} />
            <StatCard label="ATS Max" value={stats.ats_max ?? '—'} />
            <StatCard label="ATS Avg" value={stats.ats_avg ?? '—'} />
          </div>

          <div className="bg-white rounded shadow p-4">
            <h2 className="text-lg font-semibold mb-3">Applications per Day</h2>
            <div
              ref={scrollRef}
              className={`flex items-end gap-1 h-64 ${needsScroll ? 'overflow-x-auto' : 'overflow-x-hidden'}`}
            >
              {stats.daily_counts.map((d) => (
                <div
                  key={d.date}
                  className={`flex flex-col items-center justify-end h-full ${
                    needsScroll ? 'min-w-[32px]' : 'flex-1'
                  }`}
                  title={`${d.date}: ${d.count}`}
                >
                  <span className="text-xs text-gray-500 mb-1">{d.count}</span>
                  <div
                    className="w-4 bg-blue-500 rounded-t"
                    style={{ height: `${(d.count / maxCount) * 100}%`, minHeight: d.count > 0 ? '2px' : '0' }}
                  />
                  <span className="text-[10px] text-gray-400 mt-1 whitespace-nowrap">{d.date.slice(5)}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function StatCard({ label, value, small }: { label: string; value: string | number; small?: boolean }) {
  return (
    <div className="bg-white rounded shadow p-4">
      <div className="text-sm text-gray-500">{label}</div>
      <div className={small ? 'text-sm font-medium' : 'text-2xl font-bold'}>{value}</div>
    </div>
  )
}

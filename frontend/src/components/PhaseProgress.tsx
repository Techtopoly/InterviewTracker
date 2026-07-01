export default function PhaseProgress({
  current,
  total,
}: {
  current: number
  total: number | null
}) {
  if (!total) {
    return <span className="text-gray-400 text-sm">{current}/—</span>
  }
  const pct = Math.min(100, Math.round((current / total) * 100))
  return (
    <div className="flex items-center gap-2">
      <div className="w-24 h-2 bg-gray-200 rounded">
        <div className="h-2 bg-green-500 rounded" style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs text-gray-600">
        {current}/{total}
      </span>
    </div>
  )
}

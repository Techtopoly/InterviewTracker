const COLORS: Record<string, string> = {
  applied: 'bg-gray-200 text-gray-800',
  screening: 'bg-blue-200 text-blue-800',
  interviewing: 'bg-yellow-200 text-yellow-900',
  offer: 'bg-green-200 text-green-900',
  rejected: 'bg-red-200 text-red-900',
  withdrawn: 'bg-gray-300 text-gray-700',
}

export default function StatusBadge({ status }: { status: string }) {
  const cls = COLORS[status] ?? 'bg-gray-200 text-gray-800'
  return (
    <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${cls}`}>
      {status}
    </span>
  )
}

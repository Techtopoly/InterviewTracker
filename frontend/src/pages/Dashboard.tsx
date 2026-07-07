import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { STATUSES, type Application } from '../types'
import StatusBadge from '../components/StatusBadge'
import PhaseProgress from '../components/PhaseProgress'
import { formatPacific } from '../lib/datetime'
import { googleDocUrl } from '../lib/links'

function LinkBadge({ href }: { href: string | null }) {
  if (!href) return <span className="text-gray-400">—</span>
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="text-blue-600 hover:underline text-xs bg-blue-50 px-2 py-0.5 rounded"
    >
      Link
    </a>
  )
}

function NameOrLinkedIn({ name, linkedin }: { name: string | null; linkedin: string | null }): ReactNode {
  if (!name) return '—'
  if (!linkedin) return name
  return (
    <a href={linkedin} target="_blank" rel="noopener noreferrer" className="text-blue-600 hover:underline">
      {name}
    </a>
  )
}

export default function Dashboard() {
  const [apps, setApps] = useState<Application[]>([])
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    setLoading(true)
    setError('')
    api
      .listApplications(status || undefined)
      .then(setApps)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [status])

  const q = search.trim().toLowerCase()
  const visible = q
    ? apps.filter(
        (a) =>
          a.company.toLowerCase().includes(q) ||
          a.position_title.toLowerCase().includes(q),
      )
    : apps

  return (
    <div>
      <div className="flex items-center justify-between mb-4 gap-4">
        <h1 className="text-2xl font-bold">Applications</h1>
        <div className="flex items-center gap-3">
          <input
            className="border rounded px-2 py-1 text-sm"
            placeholder="Search company / position…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <label className="text-sm">
            Filter:{' '}
            <select
              className="border rounded px-2 py-1"
              value={status}
              onChange={(e) => setStatus(e.target.value)}
            >
              <option value="">All</option>
              {STATUSES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      {error && <p className="text-red-600 mb-3">{error}</p>}
      {loading ? (
        <p className="text-gray-500">Loading…</p>
      ) : apps.length === 0 ? (
        <p className="text-gray-500">
          No applications yet.{' '}
          <Link to="/new" className="text-blue-600 hover:underline">
            Add one
          </Link>
          .
        </p>
      ) : visible.length === 0 ? (
        <p className="text-gray-500">No applications match "{search}".</p>
      ) : (
        <div className="bg-white rounded shadow overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-100 text-left text-gray-600">
              <tr>
                <th className="px-4 py-2">Company</th>
                <th className="px-4 py-2">Position</th>
                <th className="px-4 py-2">Applied On</th>
                <th className="px-4 py-2">Resume</th>
                <th className="px-4 py-2">Cover Letter</th>
                <th className="px-4 py-2">Job Post</th>
                <th className="px-4 py-2">Phase</th>
                <th className="px-4 py-2">Status</th>
                <th className="px-4 py-2">ATS</th>
                <th className="px-4 py-2">Upcoming Interview</th>
                <th className="px-4 py-2">Last Contact</th>
                <th className="px-4 py-2">Hiring Manager</th>
                <th className="px-4 py-2">Recruiter</th>
                <th className="px-4 py-2">Updated</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((a) => (
                <tr key={a.id} className="border-t hover:bg-gray-50">
                  <td className="px-4 py-2">
                    <Link
                      to={`/applications/${a.id}`}
                      className="text-blue-600 hover:underline font-medium"
                    >
                      {a.company}
                    </Link>
                  </td>
                  <td className="px-4 py-2">{a.position_title}</td>
                  <td className="px-4 py-2">{a.date_submitted ?? '—'}</td>
                  <td className="px-4 py-2">
                    <LinkBadge href={a.resume_doc_id ? googleDocUrl(a.resume_doc_id) : null} />
                  </td>
                  <td className="px-4 py-2">
                    <LinkBadge href={a.cover_letter_doc_id ? googleDocUrl(a.cover_letter_doc_id) : null} />
                  </td>
                  <td className="px-4 py-2">
                    <LinkBadge href={a.position_link} />
                  </td>
                  <td className="px-4 py-2">
                    <PhaseProgress current={a.current_phase} total={a.total_phases} />
                  </td>
                  <td className="px-4 py-2">
                    <StatusBadge status={a.status} />
                  </td>
                  <td className="px-4 py-2">{a.ats_score ?? '—'}</td>
                  <td className="px-4 py-2">
                    {a.upcoming_interview ? formatPacific(a.upcoming_interview) : '—'}
                  </td>
                  <td className="px-4 py-2">
                    {a.last_contact_date
                      ? `${a.last_contact_date}${a.last_contact_name ? ` — ${a.last_contact_name}` : ''}`
                      : '—'}
                  </td>
                  <td className="px-4 py-2">
                    <NameOrLinkedIn name={a.hiring_manager_name} linkedin={a.hiring_manager_linkedin} />
                  </td>
                  <td className="px-4 py-2">
                    <NameOrLinkedIn name={a.recruiter_name} linkedin={a.recruiter_linkedin} />
                  </td>
                  <td className="px-4 py-2 text-gray-500">
                    {a.updated_at?.slice(0, 10)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

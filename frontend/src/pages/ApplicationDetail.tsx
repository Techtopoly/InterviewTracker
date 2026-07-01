import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { api } from '../api'
import {
  STATUSES,
  type ApplicationDetail as AppDetail,
  type MatchResult,
  type Round,
  type ScoreResult,
  type TailorResult,
} from '../types'
import StatusBadge from '../components/StatusBadge'
import { googleDocUrl } from '../lib/links'

const OUTCOMES = ['pending', 'passed', 'failed', 'unknown']

// scheduled_at is either an offset-bearing Pacific ISO string (from a
// scheduling confirm) or a naive `datetime-local` string typed by hand,
// which by convention is assumed to already be Pacific wall-clock time — so
// only offset-bearing strings need real timezone conversion.
function hasOffset(iso: string): boolean {
  return /Z$|[+-]\d{2}:\d{2}$/.test(iso)
}

function toDatetimeLocalValue(iso: string | null): string {
  if (!iso) return ''
  if (!hasOffset(iso)) return iso.slice(0, 16)
  const d = new Date(iso)
  if (isNaN(d.getTime())) return ''
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/Los_Angeles',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).formatToParts(d)
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? ''
  return `${get('year')}-${get('month')}-${get('day')}T${get('hour')}:${get('minute')}`
}

export default function ApplicationDetail() {
  const { id } = useParams()
  const appId = Number(id)
  const navigate = useNavigate()

  const [app, setApp] = useState<AppDetail | null>(null)
  const [form, setForm] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  // Lifted out of AiPanel so a Google Doc sync (which happens here in the
  // parent) can push freshly-synced text straight into the textareas without
  // a full app reload clobbering whatever the user is mid-typing elsewhere.
  const [resume, setResume] = useState('')
  const [cover, setCover] = useState('')

  const load = () =>
    api
      .getApplication(appId)
      .then((a) => {
        setApp(a)
        setForm({
          company: a.company ?? '',
          position_title: a.position_title ?? '',
          position_link: a.position_link ?? '',
          date_submitted: a.date_submitted ?? '',
          status: a.status ?? 'applied',
          current_phase: String(a.current_phase ?? 0),
          total_phases: a.total_phases == null ? '' : String(a.total_phases),
          job_description: a.job_description ?? '',
          hiring_manager_name: a.hiring_manager_name ?? '',
          hiring_manager_linkedin: a.hiring_manager_linkedin ?? '',
          recruiter_name: a.recruiter_name ?? '',
          recruiter_linkedin: a.recruiter_linkedin ?? '',
          last_contact_date: a.last_contact_date ?? '',
          last_contact_name: a.last_contact_name ?? '',
        })
        setResume(a.resume_text ?? '')
        setCover(a.cover_letter_text ?? '')
      })
      .catch((e) => setError(e.message))

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [appId])

  const set = (k: string, v: string) => setForm((f) => ({ ...f, [k]: v }))

  const save = async () => {
    setSaving(true)
    setError('')
    try {
      await api.updateApplication(appId, {
        company: form.company,
        position_title: form.position_title,
        position_link: form.position_link || null,
        date_submitted: form.date_submitted || null,
        status: form.status,
        current_phase: form.current_phase === '' ? 0 : Number(form.current_phase),
        total_phases: form.total_phases === '' ? null : Number(form.total_phases),
        job_description: form.job_description || null,
        hiring_manager_name: form.hiring_manager_name || null,
        hiring_manager_linkedin: form.hiring_manager_linkedin || null,
        recruiter_name: form.recruiter_name || null,
        recruiter_linkedin: form.recruiter_linkedin || null,
        last_contact_date: form.last_contact_date || null,
        last_contact_name: form.last_contact_name || null,
      })
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Save failed.')
    } finally {
      setSaving(false)
    }
  }

  const remove = async () => {
    await api.deleteApplication(appId)
    navigate('/')
  }

  if (error && !app) return <p className="text-red-600">{error}</p>
  if (!app) return <p className="text-gray-500">Loading…</p>

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <h1 className="text-2xl font-bold">
          {app.company} — {app.position_title}
        </h1>
        <StatusBadge status={app.status} />
      </div>

      {error && <p className="text-red-600 mb-3">{error}</p>}

      <div className="bg-white p-6 rounded shadow space-y-4 mb-6">
        <div className="grid grid-cols-2 gap-4">
          <Field label="Company">
            <input className="input" value={form.company} onChange={(e) => set('company', e.target.value)} />
          </Field>
          <Field label="Position title">
            <input
              className="input"
              value={form.position_title}
              onChange={(e) => set('position_title', e.target.value)}
            />
          </Field>
          <Field label="Position link">
            <input
              className="input"
              value={form.position_link}
              onChange={(e) => set('position_link', e.target.value)}
            />
          </Field>
          <Field label="Date submitted">
            <input
              type="date"
              className="input"
              value={form.date_submitted}
              onChange={(e) => set('date_submitted', e.target.value)}
            />
          </Field>
          <Field label="Status">
            <select className="input" value={form.status} onChange={(e) => set('status', e.target.value)}>
              {STATUSES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field label="Current phase">
              <input
                type="number"
                className="input"
                value={form.current_phase}
                onChange={(e) => set('current_phase', e.target.value)}
              />
            </Field>
            <Field label="Total phases">
              <input
                type="number"
                className="input"
                value={form.total_phases}
                onChange={(e) => set('total_phases', e.target.value)}
              />
            </Field>
          </div>
          <Field label="Hiring manager">
            <input
              className="input"
              value={form.hiring_manager_name}
              onChange={(e) => set('hiring_manager_name', e.target.value)}
            />
          </Field>
          <Field label="Hiring manager LinkedIn (optional)">
            <input
              className="input"
              placeholder="https://linkedin.com/in/…"
              value={form.hiring_manager_linkedin}
              onChange={(e) => set('hiring_manager_linkedin', e.target.value)}
            />
          </Field>
          <Field label="Recruiter">
            <input
              className="input"
              value={form.recruiter_name}
              onChange={(e) => set('recruiter_name', e.target.value)}
            />
          </Field>
          <Field label="Recruiter LinkedIn (optional)">
            <input
              className="input"
              placeholder="https://linkedin.com/in/…"
              value={form.recruiter_linkedin}
              onChange={(e) => set('recruiter_linkedin', e.target.value)}
            />
          </Field>
          <Field label="Last contact date">
            <input
              type="date"
              className="input"
              value={form.last_contact_date}
              onChange={(e) => set('last_contact_date', e.target.value)}
            />
          </Field>
          <Field label="Last contact name">
            <input
              className="input"
              value={form.last_contact_name}
              onChange={(e) => set('last_contact_name', e.target.value)}
            />
          </Field>
        </div>
        <Field label="Job description">
          <textarea
            className="input h-40"
            value={form.job_description}
            onChange={(e) => set('job_description', e.target.value)}
          />
        </Field>
        <div className="flex gap-3">
          <button
            onClick={save}
            disabled={saving}
            className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700 disabled:opacity-50"
          >
            {saving ? 'Saving…' : 'Save'}
          </button>
          <button
            onClick={remove}
            className="text-red-600 px-4 py-2 rounded hover:bg-red-50"
          >
            Delete
          </button>
        </div>
      </div>

      <Rounds appId={appId} rounds={app.rounds} onChange={load} />

      <div className="mt-6">
        <DocSync
          appId={appId}
          resumeDocId={app.resume_doc_id}
          coverDocId={app.cover_letter_doc_id}
          onSynced={(kind, text, docId) => {
            if (kind === 'resume') {
              setResume(text)
              setApp((a) => (a ? { ...a, resume_doc_id: docId } : a))
            } else {
              setCover(text)
              setApp((a) => (a ? { ...a, cover_letter_doc_id: docId } : a))
            }
          }}
        />
      </div>

      <div className="mt-6">
        <AiPanel
          appId={appId}
          resume={resume}
          cover={cover}
          onResumeChange={setResume}
          onCoverChange={setCover}
          onScored={load}
        />
      </div>
    </div>
  )
}

function DocSync({
  appId,
  resumeDocId,
  coverDocId,
  onSynced,
}: {
  appId: number
  resumeDocId: string | null
  coverDocId: string | null
  onSynced: (kind: 'resume' | 'cover', text: string, docId: string) => void
}) {
  const [resumeLink, setResumeLink] = useState('')
  const [coverLink, setCoverLink] = useState('')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  const syncResume = async () => {
    if (!resumeLink.trim()) return
    setBusy('resume')
    setError('')
    try {
      const res = await api.syncResumeDoc(appId, resumeLink)
      onSynced('resume', res.resume_text, res.doc_id)
      setResumeLink('')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not sync resume doc.')
    } finally {
      setBusy('')
    }
  }

  const syncCover = async () => {
    if (!coverLink.trim()) return
    setBusy('cover')
    setError('')
    try {
      const res = await api.syncCoverLetterDoc(appId, coverLink)
      onSynced('cover', res.cover_letter_text, res.doc_id)
      setCoverLink('')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not sync cover letter doc.')
    } finally {
      setBusy('')
    }
  }

  return (
    <div className="bg-white p-6 rounded shadow space-y-4">
      <h2 className="text-lg font-semibold">Connect Google Docs</h2>
      {error && <p className="text-red-600 text-sm">{error}</p>}
      <div className="grid grid-cols-2 gap-4">
        <div className="space-y-1">
          <span className="block text-sm font-medium">Resume</span>
          <p className="text-xs text-gray-500">
            {resumeDocId ? (
              <>
                Connected —{' '}
                <a
                  href={googleDocUrl(resumeDocId)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-blue-600 hover:underline"
                >
                  open doc
                </a>
              </>
            ) : (
              'Not connected'
            )}
          </p>
          <div className="flex gap-2">
            <input
              className="input"
              placeholder="Google Doc link or ID"
              value={resumeLink}
              onChange={(e) => setResumeLink(e.target.value)}
            />
            <button
              onClick={syncResume}
              disabled={!!busy}
              className="bg-gray-800 text-white px-3 py-2 rounded text-sm hover:bg-gray-900 disabled:opacity-50"
            >
              {busy === 'resume' ? 'Syncing…' : resumeDocId ? 'Re-sync' : 'Connect & Sync'}
            </button>
          </div>
        </div>
        <div className="space-y-1">
          <span className="block text-sm font-medium">Cover letter</span>
          <p className="text-xs text-gray-500">
            {coverDocId ? (
              <>
                Connected —{' '}
                <a
                  href={googleDocUrl(coverDocId)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-blue-600 hover:underline"
                >
                  open doc
                </a>
              </>
            ) : (
              'Not connected'
            )}
          </p>
          <div className="flex gap-2">
            <input
              className="input"
              placeholder="Google Doc link or ID"
              value={coverLink}
              onChange={(e) => setCoverLink(e.target.value)}
            />
            <button
              onClick={syncCover}
              disabled={!!busy}
              className="bg-gray-800 text-white px-3 py-2 rounded text-sm hover:bg-gray-900 disabled:opacity-50"
            >
              {busy === 'cover' ? 'Syncing…' : coverDocId ? 'Re-sync' : 'Connect & Sync'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

function AiPanel({
  appId,
  resume,
  cover,
  onResumeChange,
  onCoverChange,
  onScored,
}: {
  appId: number
  resume: string
  cover: string
  onResumeChange: (v: string) => void
  onCoverChange: (v: string) => void
  onScored: () => void
}) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [score, setScore] = useState<ScoreResult | null>(null)
  const [tailored, setTailored] = useState<TailorResult | null>(null)
  const [matches, setMatches] = useState<MatchResult[] | null>(null)

  const run = async (label: string, fn: () => Promise<void>) => {
    setBusy(label)
    setError('')
    try {
      await fn()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'AI request failed')
    } finally {
      setBusy('')
    }
  }

  return (
    <div className="bg-white p-6 rounded shadow">
      <h2 className="text-lg font-semibold mb-3">AI Assistant</h2>
      <p className="text-sm text-gray-500 mb-4">
        Uses the job description saved above. Paste your base resume / cover letter to score and tailor.
      </p>

      <div className="grid grid-cols-2 gap-4 mb-4">
        <label className="block">
          <span className="block text-sm font-medium mb-1">Base resume</span>
          <textarea
            className="input h-32"
            value={resume}
            onChange={(e) => onResumeChange(e.target.value)}
          />
        </label>
        <label className="block">
          <span className="block text-sm font-medium mb-1">Base cover letter</span>
          <textarea
            className="input h-32"
            value={cover}
            onChange={(e) => onCoverChange(e.target.value)}
          />
        </label>
      </div>

      {error && <p className="text-red-600 mb-3">{error}</p>}

      <div className="flex flex-wrap gap-3 mb-4">
        <button
          disabled={!!busy || !resume.trim()}
          onClick={() =>
            run('score', async () => {
              setScore(await api.scoreResume(appId, resume))
              onScored()
            })
          }
          className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700 disabled:opacity-50"
        >
          {busy === 'score' ? 'Scoring…' : 'Score Resume'}
        </button>
        <button
          disabled={!!busy || !resume.trim()}
          onClick={() =>
            run('tailor', async () => {
              setTailored(await api.tailorDocuments(appId, resume, cover))
            })
          }
          className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700 disabled:opacity-50"
        >
          {busy === 'tailor' ? 'Tailoring…' : 'Tailor Documents'}
        </button>
        <button
          disabled={!!busy}
          onClick={() =>
            run('match', async () => {
              setMatches(await api.matchStories(appId))
              onScored()
            })
          }
          className="bg-gray-800 text-white px-4 py-2 rounded hover:bg-gray-900 disabled:opacity-50"
        >
          {busy === 'match' ? 'Matching…' : 'Match Stories'}
        </button>
      </div>

      {score && (
        <div className="border rounded p-4 mb-4">
          <h3 className="font-semibold mb-1">ATS Score: {score.score ?? '—'}</h3>
          <p className="text-sm text-gray-700 mb-2">{score.summary}</p>
          <p className="text-sm">
            <span className="font-medium text-green-700">Matched:</span>{' '}
            {score.matched_keywords.join(', ') || '—'}
          </p>
          <p className="text-sm">
            <span className="font-medium text-red-700">Missing:</span>{' '}
            {score.missing_keywords.join(', ') || '—'}
          </p>
        </div>
      )}

      {tailored && (
        <div className="grid grid-cols-2 gap-4 mb-4">
          <div>
            <h3 className="font-semibold mb-1">Tailored Resume</h3>
            <pre className="text-xs whitespace-pre-wrap bg-gray-50 border rounded p-3 max-h-64 overflow-auto">
              {tailored.resume_md}
            </pre>
          </div>
          <div>
            <h3 className="font-semibold mb-1">Tailored Cover Letter</h3>
            <pre className="text-xs whitespace-pre-wrap bg-gray-50 border rounded p-3 max-h-64 overflow-auto">
              {tailored.cover_letter_md}
            </pre>
          </div>
        </div>
      )}

      {matches && (
        <div className="border rounded p-4">
          <h3 className="font-semibold mb-2">Story Matches</h3>
          {matches.length === 0 ? (
            <p className="text-sm text-gray-500">No matches returned.</p>
          ) : (
            <ul className="space-y-2">
              {matches.map((m) => (
                <li key={m.story_id} className="text-sm">
                  <span className="font-medium">Story #{m.story_id}</span> —{' '}
                  {m.relevance_score ?? '—'}/100
                  <div className="text-gray-600">{m.rationale}</div>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="block text-sm font-medium mb-1">{label}</span>
      {children}
    </label>
  )
}

function Rounds({
  appId,
  rounds,
  onChange,
}: {
  appId: number
  rounds: AppDetail['rounds']
  onChange: () => void
}) {
  const [phase, setPhase] = useState('')
  const [roundType, setRoundType] = useState('')
  const [preNotes, setPreNotes] = useState('')
  const [postNotes, setPostNotes] = useState('')

  const add = async (e: FormEvent) => {
    e.preventDefault()
    if (!phase) return
    await api.addRound(appId, {
      phase_number: Number(phase),
      round_type: roundType || null,
      pre_notes: preNotes || null,
      post_notes: postNotes || null,
    })
    setPhase('')
    setRoundType('')
    setPreNotes('')
    setPostNotes('')
    onChange()
  }

  return (
    <div className="bg-white p-6 rounded shadow">
      <h2 className="text-lg font-semibold mb-3">Interview Rounds</h2>
      {rounds.length === 0 ? (
        <p className="text-gray-500 mb-3">No rounds yet.</p>
      ) : (
        <div className="space-y-3 mb-4">
          {rounds.map((r) => (
            <RoundCard key={r.id} round={r} onChange={onChange} />
          ))}
        </div>
      )}
      <form onSubmit={add} className="space-y-2 border-t pt-4">
        <div className="flex gap-2 items-end">
          <label className="text-sm">
            <span className="block mb-1">Phase #</span>
            <input
              type="number"
              className="input w-24"
              value={phase}
              onChange={(e) => setPhase(e.target.value)}
            />
          </label>
          <label className="text-sm flex-1">
            <span className="block mb-1">Type</span>
            <input
              className="input"
              placeholder="phone screen, technical…"
              value={roundType}
              onChange={(e) => setRoundType(e.target.value)}
            />
          </label>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <label className="text-sm block">
            <span className="block mb-1">Prep notes</span>
            <textarea
              className="input h-16"
              value={preNotes}
              onChange={(e) => setPreNotes(e.target.value)}
            />
          </label>
          <label className="text-sm block">
            <span className="block mb-1">Debrief notes</span>
            <textarea
              className="input h-16"
              value={postNotes}
              onChange={(e) => setPostNotes(e.target.value)}
            />
          </label>
        </div>
        <button type="submit" className="bg-gray-800 text-white px-3 py-2 rounded hover:bg-gray-900">
          Add round
        </button>
      </form>
    </div>
  )
}

function RoundCard({ round, onChange }: { round: Round; onChange: () => void }) {
  const [form, setForm] = useState({
    round_type: round.round_type ?? '',
    scheduled_at: toDatetimeLocalValue(round.scheduled_at),
    interviewer_names: round.interviewer_names ?? '',
    pre_notes: round.pre_notes ?? '',
    post_notes: round.post_notes ?? '',
    outcome: round.outcome ?? 'pending',
  })
  const [saving, setSaving] = useState(false)

  const set = (k: keyof typeof form, v: string) => setForm((f) => ({ ...f, [k]: v }))

  const save = async () => {
    setSaving(true)
    try {
      await api.updateRound(round.id, {
        round_type: form.round_type || null,
        scheduled_at: form.scheduled_at || null,
        interviewer_names: form.interviewer_names || null,
        pre_notes: form.pre_notes || null,
        post_notes: form.post_notes || null,
        outcome: form.outcome || null,
      })
      onChange()
    } finally {
      setSaving(false)
    }
  }

  const del = async () => {
    await api.deleteRound(round.id)
    onChange()
  }

  return (
    <div className="border rounded p-4 space-y-3">
      <div className="flex items-center justify-between">
        <span className="font-medium">Phase {round.phase_number}</span>
        <button onClick={del} className="text-red-600 text-sm hover:underline">
          Remove
        </button>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Type">
          <input
            className="input"
            value={form.round_type}
            onChange={(e) => set('round_type', e.target.value)}
          />
        </Field>
        <Field label="Scheduled at (Pacific)">
          <input
            type="datetime-local"
            className="input"
            value={form.scheduled_at}
            onChange={(e) => set('scheduled_at', e.target.value)}
          />
        </Field>
        <Field label="Interviewer(s)">
          <input
            className="input"
            value={form.interviewer_names}
            onChange={(e) => set('interviewer_names', e.target.value)}
          />
        </Field>
        <Field label="Outcome">
          <select className="input" value={form.outcome} onChange={(e) => set('outcome', e.target.value)}>
            {OUTCOMES.map((o) => (
              <option key={o} value={o}>
                {o}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <Field label="Prep notes">
        <textarea
          className="input h-20"
          value={form.pre_notes}
          onChange={(e) => set('pre_notes', e.target.value)}
        />
      </Field>
      <Field label="Debrief notes">
        <textarea
          className="input h-20"
          value={form.post_notes}
          onChange={(e) => set('post_notes', e.target.value)}
        />
      </Field>
      <button
        onClick={save}
        disabled={saving}
        className="bg-blue-600 text-white px-3 py-1.5 rounded text-sm hover:bg-blue-700 disabled:opacity-50"
      >
        {saving ? 'Saving…' : 'Save round'}
      </button>
    </div>
  )
}

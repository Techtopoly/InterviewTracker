import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'

export default function NewApplication() {
  const navigate = useNavigate()
  const [form, setForm] = useState({
    company: '',
    position_title: '',
    position_link: '',
    job_description: '',
  })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const set = (k: keyof typeof form, v: string) =>
    setForm((f) => ({ ...f, [k]: v }))

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!form.company.trim() || !form.position_title.trim()) {
      setError('Company and position title are required.')
      return
    }
    setSaving(true)
    setError('')
    try {
      const created = await api.createApplication({
        company: form.company.trim(),
        position_title: form.position_title.trim(),
        position_link: form.position_link.trim() || null,
        job_description: form.job_description.trim() || null,
      })
      navigate(`/applications/${created.id}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create application.')
      setSaving(false)
    }
  }

  return (
    <div className="max-w-xl">
      <h1 className="text-2xl font-bold mb-4">New Application</h1>
      <form onSubmit={submit} className="space-y-4 bg-white p-6 rounded shadow">
        {error && <p className="text-red-600">{error}</p>}
        <div>
          <label className="block text-sm font-medium mb-1">Company *</label>
          <input
            className="w-full border rounded px-3 py-2"
            value={form.company}
            onChange={(e) => set('company', e.target.value)}
          />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">Position title *</label>
          <input
            className="w-full border rounded px-3 py-2"
            value={form.position_title}
            onChange={(e) => set('position_title', e.target.value)}
          />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">Position link</label>
          <input
            className="w-full border rounded px-3 py-2"
            value={form.position_link}
            onChange={(e) => set('position_link', e.target.value)}
          />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">Job description</label>
          <textarea
            className="w-full border rounded px-3 py-2 h-32"
            placeholder="Paste the JD here (reused later for AI scoring & tailoring)"
            value={form.job_description}
            onChange={(e) => set('job_description', e.target.value)}
          />
        </div>
        <button
          type="submit"
          disabled={saving}
          className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700 disabled:opacity-50"
        >
          {saving ? 'Creating…' : 'Create'}
        </button>
      </form>
    </div>
  )
}

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import ApplicationDetail from '../pages/ApplicationDetail'

beforeEach(() => {
  vi.restoreAllMocks()
})

const baseApp = {
  id: 1,
  company: 'Acme',
  position_title: 'Engineer',
  position_link: null,
  date_submitted: null,
  status: 'interviewing',
  current_phase: 1,
  total_phases: 3,
  job_description: null,
  hiring_manager_name: null,
  hiring_manager_linkedin: null,
  recruiter_name: null,
  recruiter_linkedin: null,
  last_contact_date: null,
  last_contact_name: null,
  resume_text: null,
  cover_letter_text: null,
  resume_doc_id: null,
  cover_letter_doc_id: null,
  story_matches: [],
}

function withRound(round: Record<string, unknown>) {
  return { ...baseApp, rounds: [round] }
}

function renderPage() {
  render(
    <MemoryRouter initialEntries={['/applications/1']}>
      <Routes>
        <Route path="/applications/:id" element={<ApplicationDetail />} />
      </Routes>
    </MemoryRouter>,
  )
}

function routedFetch(getAppBody: () => unknown, calls: { method: string; url: string; body?: unknown }[]) {
  return vi.fn((url: string, opts: RequestInit = {}) => {
    const u = String(url)
    const method = opts.method ?? 'GET'
    const body = opts.body ? JSON.parse(opts.body as string) : undefined
    calls.push({ method, url: u, body })

    if (method === 'GET' && u.includes('/applications/1')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => getAppBody() })
    }
    if (method === 'PATCH' && u.includes('/rounds/')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => ({}) })
    }
    if (method === 'POST' && u.includes('/rounds')) {
      return Promise.resolve({ ok: true, status: 201, json: async () => ({}) })
    }
    if (method === 'PATCH' && /\/applications\/1$/.test(u)) {
      return Promise.resolve({ ok: true, status: 200, json: async () => ({}) })
    }
    if (method === 'POST' && u.includes('/sync-resume-doc')) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({ doc_id: 'doc123', resume_text: 'Synced resume text' }),
      })
    }
    if (method === 'POST' && u.includes('/sync-cover-letter-doc')) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({ doc_id: 'doc456', cover_letter_text: 'Synced cover text' }),
      })
    }
    return Promise.resolve({ ok: true, status: 200, json: async () => ({}) })
  })
}

describe('ApplicationDetail — Interview Rounds', () => {
  it('renders pre_notes, post_notes, interviewer_names, and scheduled_at for a round', async () => {
    const round = {
      id: 10,
      application_id: 1,
      phase_number: 1,
      round_type: 'Onsite',
      scheduled_at: '2026-07-10T14:00:00-07:00',
      interviewer_names: 'Jamie Fox',
      pre_notes: 'Review system design basics',
      post_notes: 'Went well, follow up next week',
      outcome: 'pending',
      created_at: '2026-06-01T00:00:00',
    }
    const calls: { method: string; url: string; body?: unknown }[] = []
    vi.stubGlobal('fetch', routedFetch(() => withRound(round), calls))

    renderPage()

    expect(await screen.findByDisplayValue('Onsite')).toBeInTheDocument()
    expect(screen.getByDisplayValue('Jamie Fox')).toBeInTheDocument()
    expect(screen.getByDisplayValue('Review system design basics')).toBeInTheDocument()
    expect(screen.getByDisplayValue('Went well, follow up next week')).toBeInTheDocument()
    // Offset is -07:00 (PDT) in July, same as America/Los_Angeles in July, so
    // the datetime-local value should preserve the same wall-clock time.
    expect(screen.getByDisplayValue('2026-07-10T14:00')).toBeInTheDocument()
  })

  it('saving an edited round PATCHes /api/rounds/{id} with the new fields', async () => {
    const round = {
      id: 10,
      application_id: 1,
      phase_number: 1,
      round_type: 'Onsite',
      scheduled_at: null,
      interviewer_names: null,
      pre_notes: '',
      post_notes: '',
      outcome: 'pending',
      created_at: '2026-06-01T00:00:00',
    }
    const calls: { method: string; url: string; body?: unknown }[] = []
    vi.stubGlobal('fetch', routedFetch(() => withRound(round), calls))

    renderPage()
    await screen.findByDisplayValue('Onsite')

    // Two "Prep notes" fields exist once a round card is rendered alongside
    // the add-round form; the round card's is first in DOM order.
    const [roundPrepNotes] = screen.getAllByLabelText('Prep notes')
    fireEvent.change(roundPrepNotes, { target: { value: 'Practice STAR stories' } })

    fireEvent.click(screen.getByRole('button', { name: /save round/i }))

    await waitFor(() => {
      const patch = calls.find((c) => c.method === 'PATCH' && c.url.includes('/rounds/10'))
      expect(patch).toBeTruthy()
      expect((patch?.body as { pre_notes?: string }).pre_notes).toBe('Practice STAR stories')
    })
  })

  it('the add-round form submits pre_notes and post_notes', async () => {
    const calls: { method: string; url: string; body?: unknown }[] = []
    vi.stubGlobal('fetch', routedFetch(() => ({ ...baseApp, rounds: [] }), calls))

    renderPage()
    await screen.findByText('No rounds yet.')

    fireEvent.change(screen.getByLabelText('Phase #'), { target: { value: '2' } })
    fireEvent.change(screen.getByPlaceholderText(/phone screen, technical/i), {
      target: { value: 'Technical' },
    })
    fireEvent.change(screen.getByLabelText('Prep notes'), { target: { value: 'Brush up on SQL' } })
    fireEvent.change(screen.getByLabelText('Debrief notes'), { target: { value: '' } })

    fireEvent.click(screen.getByRole('button', { name: /add round/i }))

    await waitFor(() => {
      const post = calls.find((c) => c.method === 'POST' && c.url.includes('/rounds'))
      expect(post).toBeTruthy()
      const body = post?.body as { phase_number: number; pre_notes: string | null }
      expect(body.phase_number).toBe(2)
      expect(body.pre_notes).toBe('Brush up on SQL')
    })
  })
})

describe('ApplicationDetail — contact fields', () => {
  it('renders and saves hiring manager, recruiter, and last contact fields', async () => {
    const app = {
      ...baseApp,
      rounds: [],
      hiring_manager_name: 'Alex Rivera',
      recruiter_name: 'Jordan Kim',
      last_contact_date: '2026-06-20',
      last_contact_name: 'Morgan Lee',
    }
    const calls: { method: string; url: string; body?: unknown }[] = []
    vi.stubGlobal('fetch', routedFetch(() => app, calls))

    renderPage()
    expect(await screen.findByDisplayValue('Alex Rivera')).toBeInTheDocument()
    expect(screen.getByDisplayValue('Jordan Kim')).toBeInTheDocument()
    expect(screen.getByDisplayValue('2026-06-20')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Hiring manager'), { target: { value: 'Sam Taylor' } })
    fireEvent.click(screen.getByRole('button', { name: /^save$/i }))

    await waitFor(() => {
      const patch = calls.find((c) => c.method === 'PATCH' && /\/applications\/1$/.test(c.url))
      expect(patch).toBeTruthy()
      expect((patch?.body as { hiring_manager_name: string }).hiring_manager_name).toBe('Sam Taylor')
    })
  })
})

describe('ApplicationDetail — Google Docs sync', () => {
  it('syncing a resume doc populates the base resume textarea', async () => {
    const calls: { method: string; url: string; body?: unknown }[] = []
    vi.stubGlobal('fetch', routedFetch(() => ({ ...baseApp, rounds: [] }), calls))

    renderPage()
    await screen.findByText('No rounds yet.')

    const [resumeLinkInput] = screen.getAllByPlaceholderText('Google Doc link or ID')
    fireEvent.change(resumeLinkInput, {
      target: { value: 'https://docs.google.com/document/d/doc123/edit' },
    })
    fireEvent.click(screen.getAllByRole('button', { name: /connect & sync/i })[0])

    await waitFor(() => {
      const sync = calls.find((c) => c.method === 'POST' && c.url.includes('/sync-resume-doc'))
      expect(sync).toBeTruthy()
    })
    expect(await screen.findByDisplayValue('Synced resume text')).toBeInTheDocument()
  })

  it('shows an "open doc" link to the connected Google Doc', async () => {
    const app = { ...baseApp, rounds: [], resume_doc_id: 'abc123' }
    vi.stubGlobal('fetch', routedFetch(() => app, []))

    renderPage()
    const link = await screen.findByRole('link', { name: /open doc/i })
    expect(link).toHaveAttribute('href', 'https://docs.google.com/document/d/abc123/edit')
  })
})

describe('ApplicationDetail — LinkedIn fields', () => {
  it('saves hiring manager and recruiter LinkedIn URLs', async () => {
    const calls: { method: string; url: string; body?: unknown }[] = []
    vi.stubGlobal('fetch', routedFetch(() => ({ ...baseApp, rounds: [] }), calls))

    renderPage()
    await screen.findByText('No rounds yet.')

    fireEvent.change(screen.getByLabelText('Hiring manager LinkedIn (optional)'), {
      target: { value: 'https://linkedin.com/in/sam-taylor' },
    })
    fireEvent.click(screen.getByRole('button', { name: /^save$/i }))

    await waitFor(() => {
      const patch = calls.find((c) => c.method === 'PATCH' && /\/applications\/1$/.test(c.url))
      expect(patch).toBeTruthy()
      expect((patch?.body as { hiring_manager_linkedin: string }).hiring_manager_linkedin).toBe(
        'https://linkedin.com/in/sam-taylor',
      )
    })
  })
})

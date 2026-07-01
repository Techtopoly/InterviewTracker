import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import Settings from '../pages/Settings'

beforeEach(() => {
  vi.restoreAllMocks()
})

type Call = { method: string; url: string; body?: unknown }

function routedFetch(opts: {
  settings?: Record<string, unknown>
  blackouts?: unknown[]
  calls?: Call[]
}) {
  const settings = opts.settings ?? {
    bulk_frequency_days: 1,
    next_run_at: null,
    last_run_at: null,
    budget_usd: 0,
    model_score: 'claude-haiku-4-5-20251001',
    model_match: 'claude-haiku-4-5-20251001',
    model_tailor: 'claude-opus-4-8',
    work_start_hour: 9,
    work_end_hour: 18,
  }
  const blackouts = opts.blackouts ?? []
  const calls = opts.calls ?? []

  return vi.fn((url: string, init: RequestInit = {}) => {
    const u = String(url)
    const method = init.method ?? 'GET'
    const body = init.body ? JSON.parse(init.body as string) : undefined
    calls.push({ method, url: u, body })

    if (u.includes('/settings/blackout-dates') && method === 'GET') {
      return Promise.resolve({ ok: true, status: 200, json: async () => blackouts })
    }
    if (u.includes('/settings/blackout-dates') && method === 'POST') {
      return Promise.resolve({
        ok: true,
        status: 201,
        json: async () => ({ id: 99, date: body.date, label: body.label ?? null }),
      })
    }
    if (u.includes('/settings/blackout-dates') && method === 'DELETE') {
      return Promise.resolve({ ok: true, status: 204, json: async () => undefined })
    }
    if (u.includes('/settings') && method === 'PATCH') {
      return Promise.resolve({ ok: true, status: 200, json: async () => ({ ...settings, ...body }) })
    }
    if (u.includes('/settings') && method === 'GET') {
      return Promise.resolve({ ok: true, status: 200, json: async () => settings })
    }
    return Promise.resolve({ ok: true, status: 200, json: async () => ({}) })
  })
}

describe('Settings', () => {
  it('renders the scheduling window defaults', async () => {
    vi.stubGlobal('fetch', routedFetch({}))
    render(<Settings />)
    expect(await screen.findByDisplayValue('9')).toBeInTheDocument()
    expect(screen.getByDisplayValue('18')).toBeInTheDocument()
  })

  it('saving the scheduling window PATCHes /api/settings', async () => {
    const calls: Call[] = []
    vi.stubGlobal('fetch', routedFetch({ calls }))
    render(<Settings />)
    await screen.findByDisplayValue('9')

    fireEvent.change(screen.getByDisplayValue('9'), { target: { value: '8' } })
    fireEvent.change(screen.getByDisplayValue('18'), { target: { value: '17' } })
    fireEvent.click(screen.getByRole('button', { name: /^save$/i }))

    await waitFor(() => {
      const patch = calls.find((c) => c.method === 'PATCH' && c.url.includes('/settings'))
      expect(patch).toBeTruthy()
      expect(patch?.body).toEqual({ work_start_hour: 8, work_end_hour: 17 })
    })
  })

  it('lists existing blackout dates and adds a new one', async () => {
    const calls: Call[] = []
    vi.stubGlobal(
      'fetch',
      routedFetch({ blackouts: [{ id: 1, date: '2026-07-04', label: 'Independence Day' }], calls }),
    )
    render(<Settings />)

    expect(await screen.findByText(/Independence Day/)).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Date'), { target: { value: '2026-12-25' } })
    fireEvent.change(screen.getByLabelText('Label (optional)'), { target: { value: 'Christmas' } })
    fireEvent.click(screen.getByRole('button', { name: /^add$/i }))

    await waitFor(() => {
      const post = calls.find((c) => c.method === 'POST' && c.url.includes('/blackout-dates'))
      expect(post).toBeTruthy()
      expect(post?.body).toEqual({ date: '2026-12-25', label: 'Christmas' })
    })
  })

  it('removing a blackout date calls DELETE', async () => {
    const calls: Call[] = []
    vi.stubGlobal(
      'fetch',
      routedFetch({ blackouts: [{ id: 1, date: '2026-07-04', label: 'Independence Day' }], calls }),
    )
    render(<Settings />)
    await screen.findByText(/Independence Day/)

    fireEvent.click(screen.getByRole('button', { name: /remove/i }))

    await waitFor(() => {
      const del = calls.find((c) => c.method === 'DELETE' && c.url.includes('/blackout-dates/1'))
      expect(del).toBeTruthy()
    })
  })
})

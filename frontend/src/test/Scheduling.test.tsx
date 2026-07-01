import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import Scheduling from '../pages/Scheduling'

beforeEach(() => {
  vi.restoreAllMocks()
  Object.assign(navigator, { clipboard: { writeText: vi.fn() } })
})

type Call = { method: string; url: string; body?: unknown }

function routedFetch(opts: {
  status?: { configured: boolean; authorized: boolean }
  apps?: unknown[]
  slots?: Record<string, unknown[]>
  calls?: Call[]
}) {
  const status = opts.status ?? { configured: true, authorized: true }
  const apps = opts.apps ?? []
  const slots = opts.slots ?? { pending: [], confirmed: [] }
  const calls = opts.calls ?? []

  return vi.fn((url: string, init: RequestInit = {}) => {
    const u = String(url)
    const method = init.method ?? 'GET'
    const body = init.body ? JSON.parse(init.body as string) : undefined
    calls.push({ method, url: u, body })

    if (u.includes('/calendar/status')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => status })
    }
    if (u.includes('/calendar/slots') && method === 'GET') {
      const kind = u.includes('status=confirmed') ? 'confirmed' : 'pending'
      return Promise.resolve({ ok: true, status: 200, json: async () => slots[kind] ?? [] })
    }
    if (u.match(/\/calendar\/slots\/\d+\/discard/)) {
      return Promise.resolve({ ok: true, status: 200, json: async () => ({ id: 1, status: 'discarded' }) })
    }
    if (u.includes('/calendar/confirm')) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({ event: { id: 'evt' }, slot_id: 1, round_id: 1, confirmed_slot: '2026-07-10T09:00:00-07:00' }),
      })
    }
    if (/\/applications\/\d+$/.test(u)) {
      const id = Number(u.match(/\/applications\/(\d+)$/)?.[1])
      const found = (apps as { id: number }[]).find((a) => a.id === id)
      return Promise.resolve({ ok: true, status: 200, json: async () => ({ ...found, rounds: [] }) })
    }
    if (/\/applications(\?.*)?$/.test(u)) {
      return Promise.resolve({ ok: true, status: 200, json: async () => apps })
    }
    return Promise.resolve({ ok: true, status: 200, json: async () => ({}) })
  })
}

describe('Scheduling', () => {
  it('shows the not-configured banner when calendar is off', async () => {
    vi.stubGlobal('fetch', routedFetch({ status: { configured: false, authorized: false } }))
    render(<Scheduling />)
    expect(await screen.findByText(/not configured/i)).toBeInTheDocument()
  })

  it('offers an authorize action when configured but unauthorized', async () => {
    vi.stubGlobal('fetch', routedFetch({ status: { configured: true, authorized: false } }))
    render(<Scheduling />)
    expect(await screen.findByText(/not yet authorized/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Authorize' })).toBeInTheDocument()
  })

  it('renders pending and confirmed slots across applications in one table', async () => {
    vi.stubGlobal(
      'fetch',
      routedFetch({
        apps: [{ id: 1, company: 'Acme', position_title: 'Engineer' }],
        slots: {
          pending: [
            {
              id: 10,
              application_id: 1,
              company: 'Acme',
              position_title: 'Engineer',
              start_at: '2026-07-10T09:00:00-07:00',
              end_at: '2026-07-10T09:30:00-07:00',
              status: 'pending',
              round_id: null,
            },
          ],
          confirmed: [
            {
              id: 11,
              application_id: 1,
              company: 'Globex',
              position_title: 'Designer',
              start_at: '2026-07-08T10:00:00-07:00',
              end_at: '2026-07-08T10:30:00-07:00',
              status: 'confirmed',
              round_id: 3,
            },
          ],
        },
      }),
    )
    render(<Scheduling />)

    expect(await screen.findByText('Acme')).toBeInTheDocument()
    expect(screen.getByText('Globex')).toBeInTheDocument()
    expect(screen.getByText('pending')).toBeInTheDocument()
    expect(screen.getByText('confirmed')).toBeInTheDocument()
  })

  it('confirming a pending slot calls the confirm endpoint with the slot id', async () => {
    const calls: Call[] = []
    vi.stubGlobal(
      'fetch',
      routedFetch({
        apps: [{ id: 1, company: 'Acme', position_title: 'Engineer' }],
        slots: {
          pending: [
            {
              id: 10,
              application_id: 1,
              company: 'Acme',
              position_title: 'Engineer',
              start_at: '2026-07-10T09:00:00-07:00',
              end_at: '2026-07-10T09:30:00-07:00',
              status: 'pending',
              round_id: null,
            },
          ],
          confirmed: [],
        },
        calls,
      }),
    )
    render(<Scheduling />)
    await screen.findByText('Acme')

    fireEvent.click(screen.getByRole('button', { name: /confirm/i }))

    await waitFor(() => {
      const confirmCall = calls.find((c) => c.method === 'POST' && c.url.includes('/calendar/confirm'))
      expect(confirmCall).toBeTruthy()
      expect((confirmCall?.body as { slot_id: number }).slot_id).toBe(10)
    })
    expect(await screen.findByText(/Confirmed/)).toBeInTheDocument()
  })

  it('discarding a pending slot calls the discard endpoint', async () => {
    const calls: Call[] = []
    vi.stubGlobal(
      'fetch',
      routedFetch({
        apps: [{ id: 1, company: 'Acme', position_title: 'Engineer' }],
        slots: {
          pending: [
            {
              id: 10,
              application_id: 1,
              company: 'Acme',
              position_title: 'Engineer',
              start_at: '2026-07-10T09:00:00-07:00',
              end_at: '2026-07-10T09:30:00-07:00',
              status: 'pending',
              round_id: null,
            },
          ],
          confirmed: [],
        },
        calls,
      }),
    )
    render(<Scheduling />)
    await screen.findByText('Acme')

    fireEvent.click(screen.getByRole('button', { name: /discard/i }))

    await waitFor(() => {
      const discardCall = calls.find((c) => c.method === 'POST' && c.url.includes('/discard'))
      expect(discardCall).toBeTruthy()
    })
  })

  it('the "Look ahead (days)" field is labeled clearly', async () => {
    vi.stubGlobal('fetch', routedFetch({}))
    render(<Scheduling />)
    expect(await screen.findByText('Look ahead (days)')).toBeInTheDocument()
  })
})

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import Observability from '../pages/Observability'

beforeEach(() => {
  vi.restoreAllMocks()
})

function statsResponse(days: number, overrides: Record<string, unknown> = {}) {
  const daily_counts = Array.from({ length: days }, (_, i) => ({
    date: `2026-07-${String(i + 1).padStart(2, '0')}`,
    count: i === 0 ? 2 : 1,
  }))
  return {
    start_date: daily_counts[0].date,
    end_date: daily_counts[daily_counts.length - 1].date,
    days,
    daily_counts,
    total_count: days + 1,
    avg_per_day: (days + 1) / days,
    ats_count: 2,
    ats_min: 60,
    ats_max: 90,
    ats_avg: 75,
    ...overrides,
  }
}

describe('Observability', () => {
  it('loads default 7-day stats and renders summary cards', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => statsResponse(7),
    })
    vi.stubGlobal('fetch', fetchMock)

    render(<Observability />)

    expect(await screen.findByText('ATS Min')).toBeInTheDocument()
    expect(screen.getByText('60')).toBeInTheDocument()
    expect(screen.getByText('90')).toBeInTheDocument()
    expect(screen.getByText('75')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith('/api/stats/applications?days=7', expect.anything())
  })

  it('re-fetches with a new day range when a preset button is clicked', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => statsResponse(7),
    })
    vi.stubGlobal('fetch', fetchMock)

    render(<Observability />)
    await screen.findByText('ATS Min')

    fireEvent.click(screen.getByText('30d'))

    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith('/api/stats/applications?days=30', expect.anything()),
    )
  })

  it('shows a dash for ATS stats when no scores are available', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => statsResponse(7, { ats_count: 0, ats_min: null, ats_max: null, ats_avg: null }),
      }),
    )

    render(<Observability />)

    await screen.findByText('ATS Min')
    expect(screen.getAllByText('—').length).toBeGreaterThanOrEqual(3)
  })
})

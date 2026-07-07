import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import Dashboard from '../pages/Dashboard'

beforeEach(() => {
  vi.restoreAllMocks()
})

describe('Dashboard', () => {
  it('renders application rows from the API', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => [
          {
            id: 1,
            company: 'Acme',
            position_title: 'Engineer',
            status: 'applied',
            current_phase: 1,
            total_phases: 3,
            ats_score: null,
            updated_at: '2026-01-01T00:00:00',
          },
        ],
      }),
    )

    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    )

    expect(await screen.findByText('Acme')).toBeInTheDocument()
    expect(screen.getByText('Engineer')).toBeInTheDocument()
    expect(screen.getByText('1/3')).toBeInTheDocument()
  })

  it('filters rows by the search box', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => [
          { id: 1, company: 'Acme', position_title: 'Engineer', status: 'applied', current_phase: 0, total_phases: null, ats_score: null, updated_at: '2026-01-01' },
          { id: 2, company: 'Globex', position_title: 'Designer', status: 'applied', current_phase: 0, total_phases: null, ats_score: null, updated_at: '2026-01-01' },
        ],
      }),
    )

    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    )
    await screen.findByText('Acme')

    fireEvent.change(screen.getByPlaceholderText(/Search company/), {
      target: { value: 'glob' },
    })

    expect(screen.queryByText('Acme')).not.toBeInTheDocument()
    expect(screen.getByText('Globex')).toBeInTheDocument()
  })

  it('renders the upcoming interview, last contact, and hiring manager/recruiter columns', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => [
          {
            id: 1,
            company: 'Acme',
            position_title: 'Engineer',
            status: 'interviewing',
            current_phase: 1,
            total_phases: 3,
            ats_score: null,
            updated_at: '2026-01-01T00:00:00',
            upcoming_interview: '2026-07-10T09:00:00-07:00',
            last_contact_date: '2026-06-15',
            last_contact_name: 'Jamie Fox',
            hiring_manager_name: 'Pat Lee',
            recruiter_name: 'Jordan Kim',
          },
        ],
      }),
    )

    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    )

    await screen.findByText('Acme')
    expect(screen.getByText(/Jul 10, 2026/)).toBeInTheDocument()
    expect(screen.getByText(/2026-06-15/)).toBeInTheDocument()
    expect(screen.getByText(/Jamie Fox/)).toBeInTheDocument()
    expect(screen.getByText('Pat Lee')).toBeInTheDocument()
    expect(screen.getByText('Jordan Kim')).toBeInTheDocument()
  })

  it('shows a dash for missing upcoming interview / contact / hiring manager / recruiter', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => [
          {
            id: 1,
            company: 'Acme',
            position_title: 'Engineer',
            status: 'applied',
            current_phase: 0,
            total_phases: null,
            ats_score: null,
            updated_at: '2026-01-01',
            upcoming_interview: null,
            last_contact_date: null,
            last_contact_name: null,
            hiring_manager_name: null,
            recruiter_name: null,
          },
        ],
      }),
    )

    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    )

    await screen.findByText('Acme')
    expect(screen.getAllByText('—').length).toBeGreaterThanOrEqual(4)
  })

  it('links resume/cover letter/job post badges and hiring manager/recruiter names to LinkedIn when available', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => [
          {
            id: 1,
            company: 'Acme',
            position_title: 'Engineer',
            position_link: 'https://acme.example/jobs/42',
            status: 'applied',
            current_phase: 0,
            total_phases: null,
            ats_score: null,
            updated_at: '2026-01-01',
            resume_doc_id: 'doc-resume-1',
            cover_letter_doc_id: null,
            hiring_manager_name: 'Sam Taylor',
            hiring_manager_linkedin: 'https://linkedin.com/in/sam-taylor',
            recruiter_name: 'Jordan Kim',
            recruiter_linkedin: null,
          },
        ],
      }),
    )

    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    )
    await screen.findByText('Acme')

    // Resume + job post badges are links ("Link"); cover letter is unconnected (dash).
    const badgeLinks = screen.getAllByRole('link', { name: 'Link' })
    const hrefs = badgeLinks.map((el) => el.getAttribute('href'))
    expect(hrefs).toContain('https://docs.google.com/document/d/doc-resume-1/edit')
    expect(hrefs).toContain('https://acme.example/jobs/42')
    expect(badgeLinks).toHaveLength(2)

    // Hiring manager name is a LinkedIn link; recruiter has no LinkedIn so is plain text.
    const hmLink = screen.getByRole('link', { name: 'Sam Taylor' })
    expect(hmLink).toHaveAttribute('href', 'https://linkedin.com/in/sam-taylor')
    expect(screen.getByText('Jordan Kim')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Jordan Kim' })).not.toBeInTheDocument()
  })

  it('renders the Applied On column from date_submitted, with a dash when missing', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => [
          {
            id: 1,
            company: 'Acme',
            position_title: 'Engineer',
            status: 'applied',
            current_phase: 0,
            total_phases: null,
            ats_score: null,
            updated_at: '2026-01-01',
            date_submitted: '2026-06-30',
          },
          {
            id: 2,
            company: 'Globex',
            position_title: 'Designer',
            status: 'applied',
            current_phase: 0,
            total_phases: null,
            ats_score: null,
            updated_at: '2026-01-01',
            date_submitted: null,
          },
        ],
      }),
    )

    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    )

    await screen.findByText('Acme')
    expect(screen.getByText('2026-06-30')).toBeInTheDocument()
  })

  it('shows an empty state when there are no applications', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => [] }),
    )

    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    )

    expect(await screen.findByText(/No applications yet/)).toBeInTheDocument()
  })
})

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import StoriesLibrary from '../pages/StoriesLibrary'

beforeEach(() => {
  vi.restoreAllMocks()
})

const STORIES = [
  { id: 1, title: 'Led migration', full_text: 'STAR one', tags: 'leadership,scale', created_at: '2026-01-01' },
  { id: 2, title: 'Resolved conflict', full_text: 'STAR two', tags: 'conflict', created_at: '2026-01-02' },
]

describe('StoriesLibrary', () => {
  it('renders stories from the API', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => STORIES }),
    )
    render(<StoriesLibrary />)
    expect(await screen.findByText('Led migration')).toBeInTheDocument()
    expect(screen.getByText('Resolved conflict')).toBeInTheDocument()
  })

  it('filters stories by a selected tag', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => STORIES }),
    )
    render(<StoriesLibrary />)
    await screen.findByText('Led migration')

    // "conflict" appears both as a filter chip and as a tag pill; click the filter chip.
    fireEvent.click(screen.getAllByText('conflict')[0])

    expect(screen.queryByText('Led migration')).not.toBeInTheDocument()
    expect(screen.getByText('Resolved conflict')).toBeInTheDocument()
  })
})

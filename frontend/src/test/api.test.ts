import { describe, it, expect, vi, beforeEach } from 'vitest'
import { api } from '../api'

beforeEach(() => {
  vi.restoreAllMocks()
})

function mockFetch(body: unknown, status = 200) {
  return vi.fn().mockResolvedValue({
    ok: status < 400,
    status,
    json: async () => body,
  })
}

describe('api', () => {
  it('lists applications at the right URL', async () => {
    const f = mockFetch([{ id: 1 }])
    vi.stubGlobal('fetch', f)
    const res = await api.listApplications()
    expect(f).toHaveBeenCalledWith('/api/applications', expect.any(Object))
    expect(res).toEqual([{ id: 1 }])
  })

  it('appends a status query param', async () => {
    const f = mockFetch([])
    vi.stubGlobal('fetch', f)
    await api.listApplications('offer')
    expect(f).toHaveBeenCalledWith('/api/applications?status=offer', expect.any(Object))
  })

  it('sends POST with a JSON body when creating', async () => {
    const f = mockFetch({ id: 5 }, 201)
    vi.stubGlobal('fetch', f)
    await api.createApplication({ company: 'Acme', position_title: 'Eng' })
    const [, opts] = f.mock.calls[0]
    expect(opts.method).toBe('POST')
    expect(JSON.parse(opts.body)).toEqual({ company: 'Acme', position_title: 'Eng' })
  })

  it('returns undefined on 204 (delete)', async () => {
    const f = vi.fn().mockResolvedValue({
      ok: true,
      status: 204,
      json: async () => {
        throw new Error('no body')
      },
    })
    vi.stubGlobal('fetch', f)
    await expect(api.deleteApplication(1)).resolves.toBeUndefined()
  })

  it('throws with the server detail on error', async () => {
    vi.stubGlobal('fetch', mockFetch({ detail: 'Application not found' }, 404))
    await expect(api.getApplication(999)).rejects.toThrow('Application not found')
  })

  it('posts score-resume with application_id and resume_text', async () => {
    const f = mockFetch({ score: 80, matched_keywords: [], missing_keywords: [], summary: '' })
    vi.stubGlobal('fetch', f)
    await api.scoreResume(7, 'my resume')
    const [url, opts] = f.mock.calls[0]
    expect(url).toBe('/api/ai/score-resume')
    expect(opts.method).toBe('POST')
    expect(JSON.parse(opts.body)).toEqual({ application_id: 7, resume_text: 'my resume' })
  })

  it('posts match-stories with just the application_id', async () => {
    const f = mockFetch([])
    vi.stubGlobal('fetch', f)
    await api.matchStories(7)
    const [url, opts] = f.mock.calls[0]
    expect(url).toBe('/api/ai/match-stories')
    expect(JSON.parse(opts.body)).toEqual({ application_id: 7 })
  })
})

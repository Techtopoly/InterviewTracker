import type {
  Application,
  ApplicationDetail,
  ApplicationStats,
  BlackoutDate,
  CalendarStatus,
  MatchResult,
  ProposalResult,
  Round,
  ScheduledSlotRow,
  ScoreResult,
  Settings,
  Story,
  TailorResult,
} from './types'

const BASE = '/api'

async function req<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const res = await fetch(BASE + path, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  })
  if (!res.ok) {
    let detail = ''
    try {
      detail = (await res.json())?.detail ?? ''
    } catch {
      // no JSON body
    }
    throw new Error(detail || `Request failed: ${res.status}`)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export const api = {
  // Applications
  listApplications: (status?: string) =>
    req<Application[]>(`/applications${status ? `?status=${encodeURIComponent(status)}` : ''}`),
  getApplication: (id: number) => req<ApplicationDetail>(`/applications/${id}`),
  createApplication: (body: Partial<Application>) =>
    req<ApplicationDetail>('/applications', { method: 'POST', body: JSON.stringify(body) }),
  updateApplication: (id: number, body: Partial<Application>) =>
    req<ApplicationDetail>(`/applications/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteApplication: (id: number) =>
    req<void>(`/applications/${id}`, { method: 'DELETE' }),
  getApplicationStats: (days: number) =>
    req<ApplicationStats>(`/stats/applications?days=${encodeURIComponent(days)}`),

  // Rounds
  addRound: (appId: number, body: Partial<Round>) =>
    req<Round>(`/applications/${appId}/rounds`, { method: 'POST', body: JSON.stringify(body) }),
  updateRound: (id: number, body: Partial<Round>) =>
    req<Round>(`/rounds/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteRound: (id: number) => req<void>(`/rounds/${id}`, { method: 'DELETE' }),

  // AI (server-side Claude calls)
  scoreResume: (application_id: number, resume_text: string) =>
    req<ScoreResult>('/ai/score-resume', {
      method: 'POST',
      body: JSON.stringify({ application_id, resume_text }),
    }),
  tailorDocuments: (application_id: number, resume_text: string, cover_letter_text: string) =>
    req<TailorResult>('/ai/tailor-documents', {
      method: 'POST',
      body: JSON.stringify({ application_id, resume_text, cover_letter_text }),
    }),
  matchStories: (application_id: number) =>
    req<MatchResult[]>('/ai/match-stories', {
      method: 'POST',
      body: JSON.stringify({ application_id }),
    }),

  // Calendar
  calendarStatus: () => req<CalendarStatus>('/calendar/status'),
  calendarAuthUrl: () => req<{ auth_url: string }>('/calendar/auth-url'),
  proposeSlots: (application_id: number, slot_minutes: number, days: number, count: number) =>
    req<ProposalResult>('/calendar/propose', {
      method: 'POST',
      body: JSON.stringify({ application_id, slot_minutes, days, count }),
    }),
  listSlots: (status?: 'pending' | 'confirmed' | 'discarded') =>
    req<ScheduledSlotRow[]>(`/calendar/slots${status ? `?status=${status}` : ''}`),
  discardSlot: (slotId: number) =>
    req<{ id: number; status: string }>(`/calendar/slots/${slotId}/discard`, { method: 'POST' }),
  confirmSlot: (
    slotId: number,
    opts: { round_id?: number; round_type?: string; interviewer_names?: string; summary?: string } = {},
  ) =>
    req<{ event: unknown; slot_id: number; round_id: number; confirmed_slot: string }>(
      '/calendar/confirm',
      { method: 'POST', body: JSON.stringify({ slot_id: slotId, ...opts }) },
    ),

  // Google Docs resume/cover-letter sync
  syncResumeDoc: (appId: number, docUrlOrId: string) =>
    req<{ doc_id: string; resume_text: string }>(`/applications/${appId}/sync-resume-doc`, {
      method: 'POST',
      body: JSON.stringify({ doc_url_or_id: docUrlOrId }),
    }),
  syncCoverLetterDoc: (appId: number, docUrlOrId: string) =>
    req<{ doc_id: string; cover_letter_text: string }>(
      `/applications/${appId}/sync-cover-letter-doc`,
      { method: 'POST', body: JSON.stringify({ doc_url_or_id: docUrlOrId }) },
    ),

  // Settings
  getSettings: () => req<Settings>('/settings'),
  updateSettings: (body: Partial<Settings>) =>
    req<Settings>('/settings', { method: 'PATCH', body: JSON.stringify(body) }),
  listBlackoutDates: () => req<BlackoutDate[]>('/settings/blackout-dates'),
  addBlackoutDate: (date: string, label?: string) =>
    req<BlackoutDate>('/settings/blackout-dates', {
      method: 'POST',
      body: JSON.stringify({ date, label }),
    }),
  deleteBlackoutDate: (id: number) =>
    req<void>(`/settings/blackout-dates/${id}`, { method: 'DELETE' }),

  // Stories (used in Phase 4)
  listStories: () => req<Story[]>('/stories'),
  createStory: (body: Partial<Story>) =>
    req<Story>('/stories', { method: 'POST', body: JSON.stringify(body) }),
  updateStory: (id: number, body: Partial<Story>) =>
    req<Story>(`/stories/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteStory: (id: number) => req<void>(`/stories/${id}`, { method: 'DELETE' }),
}

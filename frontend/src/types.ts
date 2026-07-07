export interface Application {
  id: number
  company: string
  position_title: string
  position_link: string | null
  date_submitted: string | null
  resume_version: string | null
  cover_letter_version: string | null
  ats_score: number | null
  ats_notes: string | null
  resume_text: string | null
  cover_letter_text: string | null
  total_phases: number | null
  current_phase: number
  status: string
  final_result: string | null
  job_description: string | null
  hiring_manager_name: string | null
  hiring_manager_linkedin: string | null
  recruiter_name: string | null
  recruiter_linkedin: string | null
  last_contact_date: string | null
  last_contact_name: string | null
  resume_doc_id: string | null
  cover_letter_doc_id: string | null
  upcoming_interview: string | null
  created_at: string
  updated_at: string
}

export interface Round {
  id: number
  application_id: number
  phase_number: number
  round_type: string | null
  scheduled_at: string | null
  interviewer_names: string | null
  pre_notes: string | null
  post_notes: string | null
  outcome: string | null
  created_at: string
}

export interface StoryMatch {
  id: number
  application_id: number
  story_id: number
  relevance_score: number | null
  rationale: string | null
}

export interface ApplicationDetail extends Application {
  rounds: Round[]
  story_matches: StoryMatch[]
}

export interface Story {
  id: number
  title: string
  full_text: string
  tags: string | null
  created_at: string
}

// --- AI endpoint results ---
export interface ScoreResult {
  score: number | null
  matched_keywords: string[]
  missing_keywords: string[]
  summary: string
}

export interface TailorResult {
  resume_md: string
  cover_letter_md: string
}

export interface MatchResult {
  story_id: number
  relevance_score: number | null
  rationale: string
}

// --- Calendar ---
export interface CalendarStatus {
  configured: boolean
  authorized: boolean
}

export interface Slot {
  start: string
  end: string
}

export interface ProposedSlot extends Slot {
  id: number
  status: 'pending' | 'confirmed' | 'discarded'
}

export interface ProposalResult {
  proposal_id: number
  slots: ProposedSlot[]
}

// Row shape returned by GET /api/calendar/slots (joined w/ application info).
export interface ScheduledSlotRow {
  id: number
  proposal_id: number
  application_id: number
  company: string
  position_title: string
  start_at: string
  end_at: string
  status: 'pending' | 'confirmed' | 'discarded'
  round_id: number | null
  created_at: string
}

export interface Settings {
  bulk_frequency_days: number
  next_run_at: string | null
  last_run_at: string | null
  budget_usd: number
  model_score: string
  model_match: string
  model_tailor: string
  work_start_hour: number
  work_end_hour: number
}

export interface DailyCount {
  date: string
  count: number
}

export interface ApplicationStats {
  start_date: string
  end_date: string
  days: number
  daily_counts: DailyCount[]
  total_count: number
  avg_per_day: number
  ats_count: number
  ats_min: number | null
  ats_max: number | null
  ats_avg: number | null
}

export interface BlackoutDate {
  id: number
  date: string
  label: string | null
}

export const STATUSES = [
  'applied',
  'screening',
  'interviewing',
  'offer',
  'rejected',
  'withdrawn',
] as const

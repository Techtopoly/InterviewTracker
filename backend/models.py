"""Pydantic request/response schemas.

Dates/datetimes are accepted as ISO strings to avoid sqlite3 adapter
deprecations and keep storage simple; they round-trip unchanged.
"""

from typing import Optional

from pydantic import BaseModel


# --- Applications ---
class ApplicationCreate(BaseModel):
    company: str
    position_title: str
    position_link: Optional[str] = None
    date_submitted: Optional[str] = None
    resume_version: Optional[str] = None
    cover_letter_version: Optional[str] = None
    ats_score: Optional[float] = None
    ats_notes: Optional[str] = None
    resume_text: Optional[str] = None
    cover_letter_text: Optional[str] = None
    total_phases: Optional[int] = None
    current_phase: Optional[int] = None
    status: Optional[str] = None
    final_result: Optional[str] = None
    job_description: Optional[str] = None
    hiring_manager_name: Optional[str] = None
    hiring_manager_linkedin: Optional[str] = None
    recruiter_name: Optional[str] = None
    recruiter_linkedin: Optional[str] = None
    last_contact_date: Optional[str] = None
    last_contact_name: Optional[str] = None


class ApplicationUpdate(BaseModel):
    company: Optional[str] = None
    position_title: Optional[str] = None
    position_link: Optional[str] = None
    date_submitted: Optional[str] = None
    resume_version: Optional[str] = None
    cover_letter_version: Optional[str] = None
    ats_score: Optional[float] = None
    ats_notes: Optional[str] = None
    resume_text: Optional[str] = None
    cover_letter_text: Optional[str] = None
    total_phases: Optional[int] = None
    current_phase: Optional[int] = None
    status: Optional[str] = None
    final_result: Optional[str] = None
    job_description: Optional[str] = None
    hiring_manager_name: Optional[str] = None
    hiring_manager_linkedin: Optional[str] = None
    recruiter_name: Optional[str] = None
    recruiter_linkedin: Optional[str] = None
    last_contact_date: Optional[str] = None
    last_contact_name: Optional[str] = None


# --- Interview rounds ---
class RoundCreate(BaseModel):
    phase_number: int
    round_type: Optional[str] = None
    scheduled_at: Optional[str] = None
    interviewer_names: Optional[str] = None
    pre_notes: Optional[str] = None
    post_notes: Optional[str] = None
    outcome: Optional[str] = None


class RoundUpdate(BaseModel):
    phase_number: Optional[int] = None
    round_type: Optional[str] = None
    scheduled_at: Optional[str] = None
    interviewer_names: Optional[str] = None
    pre_notes: Optional[str] = None
    post_notes: Optional[str] = None
    outcome: Optional[str] = None


# --- Stories ---
class StoryCreate(BaseModel):
    title: str
    full_text: str
    tags: Optional[str] = None


class StoryUpdate(BaseModel):
    title: Optional[str] = None
    full_text: Optional[str] = None
    tags: Optional[str] = None


# --- AI endpoints ---
class ScoreResumeIn(BaseModel):
    application_id: int
    resume_text: str


class TailorIn(BaseModel):
    application_id: int
    resume_text: str
    cover_letter_text: str = ""


class MatchStoriesIn(BaseModel):
    application_id: int


# --- Calendar ---
class ProposeIn(BaseModel):
    application_id: int
    slot_minutes: int = 30
    days: int = 7
    count: int = 3


class ConfirmIn(BaseModel):
    slot_id: int
    round_id: Optional[int] = None       # attach to an existing round; omit to create a new one
    round_type: Optional[str] = None     # only used when round_id is omitted (new round)
    interviewer_names: Optional[str] = None
    summary: Optional[str] = None


# --- Settings (single-row app config) ---
class SettingsOut(BaseModel):
    bulk_frequency_days: int
    next_run_at: Optional[str] = None
    last_run_at: Optional[str] = None
    budget_usd: float
    model_score: str
    model_match: str
    model_tailor: str
    work_start_hour: int
    work_end_hour: int


class SettingsUpdate(BaseModel):
    bulk_frequency_days: Optional[int] = None
    budget_usd: Optional[float] = None
    model_score: Optional[str] = None
    model_match: Optional[str] = None
    model_tailor: Optional[str] = None
    next_run_at: Optional[str] = None
    work_start_hour: Optional[int] = None
    work_end_hour: Optional[int] = None


# --- Google Docs resume/cover-letter sync ---
class SyncDocIn(BaseModel):
    doc_url_or_id: str


# --- Blackout dates (global scheduling unavailability) ---
class BlackoutDateCreate(BaseModel):
    date: str  # 'YYYY-MM-DD'
    label: Optional[str] = None


class BlackoutDateOut(BaseModel):
    id: int
    date: str
    label: Optional[str] = None


# --- AI job queue ---
class EnqueueIn(BaseModel):
    application_id: int
    task_type: str  # score | tailor | match


class RunNowIn(BaseModel):
    application_id: int

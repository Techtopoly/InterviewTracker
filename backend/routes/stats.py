"""Observability stats: applications-per-day and ATS score summary over an
adjustable trailing window.
"""

import sqlite3
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query

from db import get_conn

router = APIRouter(prefix="/api/stats", tags=["stats"])


@router.get("/applications")
def application_stats(
    days: int = Query(default=7, ge=1, le=365),
    conn: sqlite3.Connection = Depends(get_conn),
):
    end_date = date.today()
    start_date = end_date - timedelta(days=days - 1)

    rows = conn.execute(
        "SELECT date_submitted, ats_score FROM applications "
        "WHERE date_submitted IS NOT NULL AND date_submitted >= ? AND date_submitted <= ?",
        (start_date.isoformat(), end_date.isoformat()),
    ).fetchall()

    counts_by_day = {}
    ats_scores = []
    for row in rows:
        counts_by_day[row["date_submitted"]] = counts_by_day.get(row["date_submitted"], 0) + 1
        if row["ats_score"] is not None:
            ats_scores.append(row["ats_score"])

    daily_counts = []
    d = start_date
    while d <= end_date:
        iso = d.isoformat()
        daily_counts.append({"date": iso, "count": counts_by_day.get(iso, 0)})
        d += timedelta(days=1)

    total_count = sum(c["count"] for c in daily_counts)

    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "days": days,
        "daily_counts": daily_counts,
        "total_count": total_count,
        "avg_per_day": round(total_count / days, 2),
        "ats_count": len(ats_scores),
        "ats_min": min(ats_scores) if ats_scores else None,
        "ats_max": max(ats_scores) if ats_scores else None,
        "ats_avg": round(sum(ats_scores) / len(ats_scores), 2) if ats_scores else None,
    }

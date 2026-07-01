"""Pacific-time helpers shared by scheduling code.

All interview scheduling is assumed to happen in Pacific time. `ZoneInfo`
resolves PST vs PDT correctly per-date via the IANA tz database (no
hand-rolled DST math). `tzdata` is a pinned dependency because Windows has no
OS-level IANA tz database for `zoneinfo` to fall back on.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")


def parse_as_pacific(iso: str) -> datetime:
    """Parse an ISO datetime string as a Pacific-aware datetime.

    If the string carries an offset/Z, convert it to Pacific. If it's naive
    (e.g. a manually-typed `datetime-local` value with no offset), assume
    it's already Pacific wall-clock time.
    """
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=PACIFIC)
    return dt.astimezone(PACIFIC)

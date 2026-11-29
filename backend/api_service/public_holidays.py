"""Singapore public holidays for the years covered by the capstone export."""
from datetime import date

# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [tz] timezone assumption or conversion · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry
HOLIDAY_SOURCE = 'https://www.mom.gov.sg/employment-practices/public-holidays'

# MOM's published dates include Polling Day 2025 and the announced
# Monday observances for Sunday holidays in 2026.
_HOLIDAYS = {
    2025: {(1, 1), (1, 29), (1, 30), (3, 31), (4, 18), (5, 1), (5, 3),
           (5, 12), (6, 7), (8, 9), (10, 20), (12, 25)},
    2026: {(1, 1), (2, 17), (2, 18), (3, 21), (4, 3), (5, 1), (5, 27),
           (5, 31), (6, 1), (8, 9), (8, 10), (11, 8), (11, 9), (12, 25)},
}


def is_public_holiday(day: date) -> bool | None:
    """Return unknown when the reference does not cover the supplied year."""
    holidays = _HOLIDAYS.get(day.year)
    # [honest] years outside the published MOM reference stay unknown, never assumed.
    return (day.month, day.day) in holidays if holidays is not None else None

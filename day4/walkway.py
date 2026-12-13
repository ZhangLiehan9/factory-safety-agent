"""Evaluate the C team's simulated walkway SOP at the event date."""
from datetime import date
from math import isfinite


def applicable_rule(occurred_on):
    day = date.fromisoformat(occurred_on)
    if day < date(2025, 1, 1):
        return None
    if day < date(2026, 1, 1):
        return {"version": "v1.0", "clause": "第 1 条", "effective_on": "2025-01-01"}
    return {"version": "v2.0", "clause": "第 1 条", "effective_on": "2026-01-01"}


def assess(occurred_on, *, crossing=None, seconds=None, gap=None):
    rule = applicable_rule(occurred_on)
    missing = {"business": ["authorization_work_order"], "visual": ["judgeable_video"]}.get(gap, [])
    if rule is None:
        missing.append("applicable_rule")
    if gap != "visual" and crossing is None:
        missing.append("confirmed_crossing")
    if rule and rule["version"] == "v2.0" and crossing is True:
        if seconds is None:
            missing.append("confirmed_crossing_duration")
        elif not isfinite(seconds) or seconds < 0:
            raise ValueError("Crossing duration must be finite and non-negative")
    if missing:
        return {"rule": rule, "decision": "review_required", "missing": missing}
    alert = crossing is True and (rule["version"] == "v1.0" or seconds > 5)
    return {"rule": rule, "decision": "alert" if alert else "no_alert", "missing": []}

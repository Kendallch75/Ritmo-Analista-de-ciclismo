from math import sqrt
from collections.abc import Iterable

MIN_LENGTH_M = 500
MIN_GRADE_PCT = 3
MIN_SCORE = 1500
MAX_GAP_M = 300
MAX_GAP_DESCENT_M = 20
CATEGORY_THRESHOLDS = ((80_000, "HC"), (64_000, "1"), (32_000, "2"), (16_000, "3"), (8_000, "4"))


def climb_category(score: float) -> str:
    return next((category for threshold, category in CATEGORY_THRESHOLDS if score > threshold), "minor")


def average_grade(length_m: float, net_m: float) -> float:
    horizontal_squared = length_m**2 - net_m**2
    return 100 * net_m / sqrt(horizontal_squared) if horizontal_squared > 0 else 0


def summarize_climb(parts: list[dict], number: int) -> dict | None:
    first, last = parts[0], parts[-1]
    length = last["end_m"] - first["start_m"]
    net = last["alt_end_m"] - first["alt_start_m"]
    grade = average_grade(length, net)
    score = round(length * grade, 6)
    if length < MIN_LENGTH_M or round(grade, 8) < MIN_GRADE_PCT or score < MIN_SCORE:
        return None
    slopes = [part["max_grade_pct"] for part in parts if part.get("max_grade_pct") is not None
              and part["type"] != "downhill"]
    moving_s = sum(part.get("moving_s") or 0 for part in parts)
    ascent = sum(part["ascent_m"] for part in parts)
    climb = {"id": first["id"], "number": number, "category": climb_category(score), "score": score,
             "start_m": first["start_m"], "end_m": last["end_m"], "length_m": length,
             "start_t": first["start_t"], "end_t": last["end_t"],
             "duration_s": last["end_t"] - first["start_t"], "moving_s": moving_s,
             "alt_start_m": first["alt_start_m"], "alt_end_m": last["alt_end_m"],
             "ascent_m": ascent, "net_m": net, "grade_pct": grade,
             "max_grade_pct": max(slopes, default=None), "vam_mh": ascent * 3600 / moving_s if moving_s else None}
    for metric in ("kcal", "work_kj"):
        covered = [part[metric] for part in parts if part.get(metric) is not None]
        climb[metric] = sum(covered) if covered else None
    return climb


def climbs_from_segments(segments: Iterable[dict]) -> list[dict]:
    """Build a ride's visible climbs from its ordered, disjoint terrain segments."""
    climbs: list[dict] = []
    parts: list[dict] = []
    gap: list[dict] = []
    previous = None
    gap_descent = 0.0

    def finish() -> None:
        nonlocal gap_descent
        if parts:
            climb = summarize_climb(parts, len(climbs) + 1)
            if climb is not None:
                climbs.append(climb)
        parts.clear()
        gap.clear()
        gap_descent = 0.0

    for segment in segments:
        if previous is not None and (abs(previous["end_m"] - segment["start_m"]) > .001 or
                                     abs(previous["end_t"] - segment["start_t"]) > .001):
            finish()
        previous = segment
        rising = (segment["type"] == "uphill" and segment["net_m"] > 0) or (
            segment.get("grade_pct") or 0) >= MIN_GRADE_PCT
        if rising:
            if gap:
                length = segment["end_m"] - parts[0]["start_m"]
                net = segment["alt_end_m"] - parts[0]["alt_start_m"]
                if average_grade(length, net) < MIN_GRADE_PCT and parts[-1]["end_m"] - parts[0]["start_m"] >= MIN_LENGTH_M:
                    finish()
                else:
                    parts.extend(gap)
                    gap.clear()
                    gap_descent = 0.0
            parts.append(segment)
        elif parts:
            gap.append(segment)
            gap_descent += segment["descent_m"]
            if segment["end_m"] - parts[-1]["end_m"] > MAX_GAP_M or gap_descent > MAX_GAP_DESCENT_M:
                finish()
    finish()
    return climbs

from datetime import date, timedelta
from statistics import mean, pstdev

METHODS = ("tss_measured", "tss_estimated", "trimp", "srpe")
DEFAULT_TSB = [-30, -15, -5, 5, 25]


def load_values(metrics: dict, rpe: float | None) -> dict:
    return {
        "tss_measured": metrics.get("tss") if metrics.get("power_source") == "measured" else None,
        "tss_estimated": metrics.get("tss") if metrics.get("power_source") in ("estimated", "mixed") else None,
        "trimp": metrics.get("trimp"),
        "srpe": metrics["timer_s"] / 60 * rpe if rpe is not None else None,
    }


def daily_series(start: date, end: date, load: dict[date, float | None],
                 rest: set[date], chronic: float = 42, acute: float = 7,
                 initial: tuple[float, float] = (0, 0)) -> list[dict]:
    ctl, atl = initial
    result = []
    known = 0
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        amount = load.get(day, 0.0 if day in rest else None)
        tsb = ctl - atl
        if amount is not None:
            ctl += (amount - ctl) / chronic
            atl += (amount - atl) / acute
            known += 1
        result.append({"date": day.isoformat(), "load": amount, "ctl": ctl if known else None,
                       "atl": atl if known else None, "tsb": tsb if known else None,
                       "status": "missing" if amount is None else "rest" if day in rest and day not in load else "activity",
                       "coverage": known / (offset + 1), "initialized": known >= chronic})
    return result


def monotony(values: list[float | None]) -> dict:
    if not values or any(x is None for x in values):
        return {"monotony": None, "strain": None}
    deviation = pstdev(values)
    factor = mean(values) / deviation if deviation else None
    return {"monotony": factor, "strain": sum(values) * factor if factor is not None else None}


def recovery_score(recovery: dict, history: list[dict], latest: dict, form: dict,
                   weights: dict) -> dict:
    values = {}
    for field, sign in (("sleep_hours", 1), ("hrv", 1), ("resting_hr", -1)):
        samples = [r[field] for r in history if r.get(field) is not None]
        if recovery.get(field) is not None and len(samples) >= 5:
            scale = max(pstdev(samples), abs(mean(samples)) * .04, .1)
            values[field] = 50 + 20 * sign * (recovery[field] - mean(samples)) / scale
    for field, value in (("soreness", recovery.get("soreness")), ("fatigue", recovery.get("fatigue")),
                         ("rpe", latest.get("rpe"))):
        if value is not None:
            values[field] = 100 - 10 * value
    if form.get("initialized") and form.get("tsb") is not None and form.get("atl", 0) > 0:
        values["balance"] = 50 + 40 * form["tsb"] / form["atl"]
    if form.get("initialized") and form.get("atl") is not None and form.get("ctl", 0) > 0:
        values["recent_load"] = 50 + 30 * (1 - form["atl"] / form["ctl"])
    present = sum(weights.get(k, 1.0) for k in values)
    possible = sum(weights.values())
    score = (round(sum(weights.get(k, 1.0) * max(0, min(100, v)) for k, v in
                       values.items()) / present) if present and len(values) >= 2 else None)
    return {"score": score, "coverage": min(1, present / possible) if possible else 0,
            "signals": list(values), "experimental": True}

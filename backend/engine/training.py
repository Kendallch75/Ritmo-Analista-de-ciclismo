from datetime import date, timedelta
from statistics import mean, pstdev

METHODS = ("tss_measured", "tss_estimated", "trimp", "srpe")
DEFAULT_TSB = [-30, -15, -5, 5, 25]
RULES = {"short_sleep_hours": 6, "high_fatigue": 7, "hard_if": .9, "hard_sessions": 2,
         "streak_days": 3, "known_days": 5, "readiness_min": 72, "quality_focus": "endurance"}
QUALITY_SESSIONS = {"endurance": "Rodaje de resistencia en Z2", "tempo": "Entrenamiento tempo",
                    "sweetspot": "Entrenamiento Sweet Spot", "threshold": "Entrenamiento de umbral",
                    "vo2max": "Entrenamiento VO₂ máx.", "race": "Preparación para competición"}
TSB_LABELS = ("Fatiga elevada", "Fatigado", "Carga productiva",
              "Equilibrado", "Fresco", "Carga reciente reducida")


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


def recommendation(series: list[dict], recent: list[dict], recovery: dict,
                   baseline: list[dict], method: str, thresholds: list, load_24h: float | None = None,
                   rules: dict | None = None, readiness: dict | None = None) -> dict:
    rules = {**RULES, **(rules or {})}
    readiness = readiness or {}
    latest = series[-1] if series else {}
    tsb = latest.get("tsb")
    state = None
    if method.startswith("tss") and tsb is not None:
        state = TSB_LABELS[sum(tsb >= cutoff for cutoff in thresholds)]
    reasons = []
    valid3 = [r["load"] for r in series[-3:] if r["load"] is not None]
    valid7 = [r["load"] for r in series[-7:] if r["load"] is not None]
    trend = (mean(valid3) - mean(valid7)) if valid3 and valid7 else None
    oldest = (date.fromisoformat(latest["date"]) - timedelta(days=2)).isoformat() if latest.get("date") else ""
    recent_three = [r for r in recent if r["date"] >= oldest]
    hard = sum((r.get("rpe") or 0) >= 7 or (r.get("if") or 0) >= rules["hard_if"]
               or sum((r.get("power_zones_s") or [])[3:]) >= 900 for r in recent_three)
    streak = 0
    by_date = {r["date"]: r for r in recent}
    if latest.get("date"):
        current = date.fromisoformat(latest["date"])
        if current.isoformat() not in by_date:
            current -= timedelta(days=1)
        while current.isoformat() in by_date:
            streak += 1
            current -= timedelta(days=1)
    poor_sleep = recovery.get("sleep_hours") is not None and recovery["sleep_hours"] < rules["short_sleep_hours"]
    fatigue = max(recovery.get("fatigue") or 0, recovery.get("soreness") or 0) >= rules["high_fatigue"]
    unusual_hr = False
    if recovery.get("resting_hr") is not None:
        samples = [r["resting_hr"] for r in baseline if r.get("resting_hr") is not None]
        unusual_hr = len(samples) >= 5 and recovery["resting_hr"] > mean(samples) + max(5, 2 * pstdev(samples))
    if recovery.get("illness") or recovery.get("pain") or recovery.get("symptoms"):
        return {"title": "Descanso", "reasons": ["Registraste síntomas, dolor o enfermedad."], "state": state}
    if poor_sleep:
        reasons.append("Las horas de sueño quedaron por debajo de tu umbral configurado.")
    if fatigue:
        reasons.append("Registraste un nivel alto de fatiga o molestias musculares.")
    if load_24h is not None and len(valid7) >= 5 and mean(valid7) > 0 and load_24h > 2 * mean(valid7):
        reasons.append("La carga registrada en las \u00faltimas 24 horas supera el doble de la media diaria reciente.")
    hrv_samples = [r["hrv"] for r in baseline if r.get("hrv") is not None]
    if recovery.get("hrv") is not None and len(hrv_samples) >= 5 and recovery["hrv"] < mean(hrv_samples) - max(5, 2 * pstdev(hrv_samples)):
        reasons.append("La HRV registrada est\u00e1 por debajo de tu referencia reciente.")
    if unusual_hr:
        reasons.append("La frecuencia cardíaca en reposo supera tu referencia reciente.")
    if hard >= rules["hard_sessions"]:
        reasons.append(f"Hay {hard} sesiones exigentes en los últimos tres días.")
    if streak >= rules["streak_days"]:
        reasons.append(f"Llevas {streak} días consecutivos con sesiones registradas.")
    if state in TSB_LABELS[:2] and latest.get("initialized"):
        reasons.append(f"El balance de carga al inicio del día fue {tsb:.0f}.")
    if any((r.get("decoupling_pct") or 0) >= 7 for r in recent_three):
        reasons.append("Un esfuerzo estable reciente presentó desacoplamiento elevado.")
    if trend is not None and len(valid3) == 3 and len(valid7) == 7 and mean(valid3) > 1.3 * mean(valid7):
        reasons.append("La carga media de tres días supera la media de la última semana.")
    if reasons:
        if fatigue and (poor_sleep or hard >= rules["hard_sessions"]):
            title = "Descanso"
        elif state == TSB_LABELS[0] and latest.get("initialized"):
            title = "Reducción temporal de carga"
        else:
            title = "Recuperación activa"
    elif len(valid7) < rules["known_days"] or (recent_three and all((r.get("confidence") or 0) < 2 for r in recent_three)
                                              and method.startswith("tss")):
        title = "Rodaje suave según sensaciones"
        reasons.append("La cobertura o calidad del historial de carga todavía es limitada.")
    elif (readiness.get("score") or 0) >= rules["readiness_min"] and readiness.get("coverage", 0) >= .4 and (
            latest.get("initialized") and state in TSB_LABELS[3:5]):
        title = QUALITY_SESSIONS[rules["quality_focus"]]
        reasons.append("El balance de carga y las señales de recuperación permiten considerar la sesión configurada.")
    elif recovery.get("fatigue") is not None and recovery["fatigue"] >= rules["high_fatigue"] * .7:
        title = "Rodaje suave en Z1"
        reasons.append("Registraste fatiga moderada en el seguimiento de hoy.")
    else:
        title = QUALITY_SESSIONS["endurance"]
        reasons.append("La carga reciente permite considerar un esfuerzo moderado.")
    if len(series) >= 21 and latest.get("initialized") and series[-21].get("ctl") and (
            latest["ctl"] < .85 * series[-21]["ctl"] and sum(row["load"] is not None for row in series[-21:]) >= 15):
        reasons.append("La carga crónica descendió durante las últimas tres semanas.")
    return {"title": title, "reasons": reasons, "state": state, "hard_sessions": hard,
            "last_24h": load_24h, "load_3d": sum(valid3) if valid3 else None,
            "load_7d": sum(valid7) if valid7 else None, "trend": trend}

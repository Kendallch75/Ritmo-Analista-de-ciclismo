from dataclasses import dataclass, replace

import numpy as np

from .cleaning import Timeline, smooth

DRAFTING_CONTEXTS = {"group", "drafting"}
MAX_DRAFTING_REDUCTION = .95


@dataclass(frozen=True)
class Parameters:
    body_kg: float = 62
    equipment_kg: float = 10
    cda: float = 0.32
    crr: float = 0.004
    drivetrain: float = 0.97
    efficiency: float = 0.22
    gravity: float = 9.80665
    inertia_kg: float = 0
    headwind_mps: float | None = None
    ambient_c: float | None = None
    pressure_pa: float | None = None
    context: str = "solo"
    energy_model: str = "gross"
    resting_w: float = 80
    incremental_efficiency: float = 0.24
    coasting_w: float = 30
    drafting_reduction: float = 0

    @property
    def kg(self) -> float:
        return self.body_kg + self.equipment_kg

    @property
    def effective_drafting_reduction(self) -> float:
        return self.drafting_reduction if self.context in DRAFTING_CONTEXTS else 0.0


def air_density(altitude_m: np.ndarray, parameters: Parameters) -> np.ndarray | float:
    if parameters.pressure_pa is not None and parameters.ambient_c is not None:
        return parameters.pressure_pa / (287.05 * (parameters.ambient_c + 273.15))
    return 1.225 * np.maximum(1 - 0.0000225577 * altitude_m, 0)**4.25588


def components(v0, v1, rise, time, altitude, p: Parameters, *,
               speed_factor: float = 1, grade_bias: float = 0) -> dict[str, np.ndarray]:
    v0, v1 = v0 * speed_factor, v1 * speed_factor
    v = (v0 + v1) / 2
    dzdt = rise / time + grade_bias * v
    sin = np.divide(dzdt, v, out=np.zeros_like(v), where=v > 0.3)
    sin = np.where(np.isfinite(dzdt) & (np.abs(sin) <= 0.5), sin, np.nan)
    rho = air_density(altitude, p)
    relative = v + (p.headwind_mps or 0)
    grav = p.kg * p.gravity * v * sin
    roll = p.crr * p.kg * p.gravity * v * np.sqrt(1 - sin**2)
    effective_cda = p.cda * (1 - p.effective_drafting_reduction)
    aero = 0.5 * rho * effective_cda * relative * np.abs(relative) * v
    accel = 0.5 * (p.kg + p.inertia_kg) * (v1**2 - v0**2) / time
    wheel = grav + roll + aero + accel
    return {"gravity": grav, "rolling": roll, "aero": aero, "acceleration": accel,
            "wheel": wheel, "estimated": np.maximum(0, wheel / p.drivetrain), "sin_grade": sin}


def estimate(timeline: Timeline, p: Parameters) -> tuple[dict, dict]:
    line = timeline
    active = line.valid & ~line.paused
    speed = smooth(line.t, line.x["speed"], active, 3)
    alt = smooth(line.t, line.x["altitude"], active, 7)
    rise = np.diff(alt)
    result = components(speed[:-1], speed[1:], rise, line.dt, (alt[:-1] + alt[1:]) / 2, p)
    known_stationary = active & (speed[:-1] < 0.3) & (speed[1:] < 0.3)
    for key, values in result.items():
        values[~active] = np.nan
        values[known_stationary] = 0
    measured = line.x["power"][:-1].copy()
    measured[~active] = np.nan
    result["measured"] = measured
    result["power"] = np.where(np.isfinite(measured), measured, result["estimated"])
    result["coasting"] = active & line.moving & ~np.isfinite(measured) & (result["wheel"] <= 0)
    result["coasting"] |= active & line.moving & (measured == 0)
    result["recorded_coasting"] = active & line.moving & (measured == 0)
    result["confidence"] = np.select(
        [np.isfinite(measured),
         np.isfinite(result["estimated"]) & (np.abs(result["acceleration"]) > 250),
         np.isfinite(result["estimated"]) & ((result["sin_grade"] < -0.015) |
          (p.context in DRAFTING_CONTEXTS) | (p.headwind_mps is None) & (result["sin_grade"] < 0.035)),
         np.isfinite(result["estimated"]) & (result["sin_grade"] >= .035) &
         (np.abs(result["acceleration"]) < 45)],
        [4, 1, 2, 3], default=np.where(np.isfinite(result["estimated"]), 2.5, np.nan))
    return result, {"speed": speed, "alt": alt, "rise": rise, "active": active,
                    "stationary": known_stationary}


def sensitivity(line: Timeline, result: dict, prepared: dict, p: Parameters) -> dict:
    v, h = prepared["speed"], prepared["alt"]
    measured, estimated = result["measured"], result["estimated"]
    valid = np.isfinite(result["power"])
    if not np.any(valid):
        return {}
    wind = p.headwind_mps or 0
    variation = {
        "cda": (replace(p, cda=p.cda * .85), replace(p, cda=p.cda * 1.15), 1, 1, 0),
        "crr": (replace(p, crr=p.crr * .75), replace(p, crr=p.crr * 1.25), 1, 1, 0),
        "viento": (replace(p, headwind_mps=wind - 2), replace(p, headwind_mps=wind + 2), 1, 1, 0),
        "masa": (replace(p, body_kg=p.body_kg * .97), replace(p, body_kg=p.body_kg * 1.03), 1, 1, 0),
        "elevación": (p, p, 1, 1, .005),
        "velocidad": (p, p, .97, 1.03, 0),
    }
    reduction = p.effective_drafting_reduction
    if reduction:
        variation["rebufo"] = (
            replace(p, drafting_reduction=max(0, reduction - .10)),
            replace(p, drafting_reduction=min(MAX_DRAFTING_REDUCTION, reduction + .10)),
            1, 1, 0,
        )
    base = float(np.dot(result["power"][valid], line.dt[valid]))
    low, high = base, base
    deviations = {}
    for label, (lower, upper, lo_v, hi_v, grade_error) in variation.items():
        total = []
        for candidate, factor, bias in ((lower, lo_v, -grade_error), (upper, hi_v, grade_error)):
            model = components(v[:-1], v[1:], prepared["rise"], line.dt, (h[:-1] + h[1:]) / 2,
                               candidate, speed_factor=factor, grade_bias=bias)["estimated"]
            model = np.where(np.isfinite(model) & ~prepared["stationary"], model, estimated)
            watts = np.where(np.isfinite(measured), measured, model)
            total.append(float(np.dot(watts[valid], line.dt[valid])))
        low += min(0, min(total) - base)
        high += max(0, max(total) - base)
        deviations[label] = round(abs(total[1] - total[0]) / 1000, 2)
    lo = max(0, low)
    answer = {"work_kj": [lo / 1000, base / 1000, high / 1000],
              "sensitivity_kj": dict(sorted(deviations.items(), key=lambda row: -row[1]))}
    if p.energy_model == "gross":
        answer["kcal"] = [lo / (4184 * max(.26, p.efficiency)),
                          base / (4184 * p.efficiency), high / (4184 * min(.18, p.efficiency))]
    else:
        coasting = p.coasting_w * float(line.dt[result["coasting"] & valid].sum())
        resting = p.resting_w * float(line.dt[valid | line.paused].sum())
        efficiencies = (min(.55, p.incremental_efficiency + .03), p.incremental_efficiency,
                        max(.07, p.incremental_efficiency - .03))
        active = [(work / efficiency + coasting) / 4184
                  for work, efficiency in zip((lo, base, high), efficiencies)]
        answer["active_kcal"] = active
        answer["kcal"] = [value + resting / 4184 for value in active]
    return answer

from dataclasses import asdict

import numpy as np

from .cleaning import Timeline, clean
from .fit import FitActivity
from .geography import Geometry, profile
from .performance import (decoupling, maximum, regular_runs, weight_mean,
                          window_stats, zone_boundaries, zones)
from .physics import Parameters, estimate, sensitivity

VERSION = "1.1.0"


def summary(t, distance, speed, hr, valid, paused, moving, series,
            p: Parameters, athlete: dict, start: float, stop: float) -> dict:
    begin, end = t[:-1], t[1:]
    dt = np.maximum(0, np.minimum(end, stop) - np.maximum(begin, start))
    recording = dt * (valid & ~paused)
    power, measured, estimated = (series[key] for key in ("power", "measured", "estimated"))
    measured_s = float(recording[np.isfinite(measured)].sum())
    modeled_s = float(recording[~np.isfinite(measured) & np.isfinite(estimated)].sum())
    timer_s = float(dt[~paused].sum())
    coverage = (measured_s + modeled_s) / timer_s if timer_s else 0
    confidence = weight_mean(series["confidence"], recording)
    source = "mixed" if measured_s and modeled_s else "measured" if measured_s else (
        "estimated" if modeled_s else None)
    if confidence is not None:
        confidence *= .55 + .45 * coverage
    good = np.isfinite(power) & (recording > 0)
    power_mean = weight_mean(power, recording)
    npower, curve = window_stats(regular_runs(t, power, recording > 0, start, stop))
    if coverage < .8:
        npower = None
    energy_j = float(np.dot(power[good], recording[good])) if np.any(good) else None
    kcal = active_kcal = None
    if energy_j is not None and p.energy_model == "gross":
        kcal = energy_j / (4184 * p.efficiency)
    elif energy_j is not None:
        coasting_s = float(recording[series["coasting"] & good].sum())
        active_kcal = (energy_j / p.incremental_efficiency + coasting_s * p.coasting_w) / 4184
        kcal = active_kcal + p.resting_w * (measured_s + modeled_s + float(dt[paused].sum())) / 4184
    hr_mean = weight_mean(hr, recording)
    rest, max_hr = athlete.get("hr_rest"), athlete.get("hr_max")
    trimp = None
    has_hr = np.isfinite(hr) & (recording > 0)
    if rest and max_hr and max_hr > rest and timer_s and recording[has_hr].sum() / timer_s >= .8:
        relative_hr = np.clip((hr[has_hr] - rest) / (max_hr - rest), 0, 1)
        a, b = athlete.get("trimp_a", .64), athlete.get("trimp_b", 1.92)
        trimp = float(np.dot(recording[has_hr] / 60, a * relative_hr * np.exp(b * relative_hr)))
    distance_m = None
    if np.any(np.isfinite(distance)):
        if len(t) == 1:
            distance_m = 0.0
        else:
            distance_m = float(np.interp(stop, t, distance) - np.interp(start, t, distance))
    moving_s = float(dt[moving].sum())
    return {
        "duration_s": stop - start, "timer_s": timer_s, "moving_s": moving_s,
        "distance_m": distance_m, "mean_speed_mps": weight_mean(speed, dt * moving),
        "max_speed_mps": maximum(speed, recording), "hr_mean": hr_mean,
        "hr_max": maximum(hr, recording), "power_mean_w": power_mean,
        "power_moving_w": weight_mean(power, dt * moving), "power_max_w": maximum(power, recording),
        "power_measured_w": weight_mean(measured, recording),
        "power_estimated_w": weight_mean(estimated, recording * ~np.isfinite(measured)),
        "power_wkg": power_mean / p.body_kg if power_mean is not None else None,
        "power_source": source, "power_coverage": coverage, "measured_s": measured_s,
        "estimated_s": modeled_s, "np_w": npower,
        "vi": npower / power_mean if npower is not None and power_mean else None,
        "ef": npower / hr_mean if npower is not None and hr_mean else None,
        "decoupling_pct": decoupling(power, hr, recording, begin, end, start, stop),
        "trimp": trimp, "work_kj": energy_j / 1000 if energy_j is not None else None,
        "kcal": kcal, "active_kcal": active_kcal,
        "kcal_per_hour": kcal * 3600 / timer_s if kcal is not None and timer_s else None,
        "power_curve": curve, "confidence": confidence,
        **training_intensity(npower, float(measured_s + modeled_s), athlete),
        **zone_times(power, hr, recording, zone_boundaries(athlete)),
        "coasting_inferred_s": float(recording[series["coasting"] & ~series["recorded_coasting"]].sum()),
    }


def training_intensity(npower: float | None, power_s: float, athlete: dict) -> dict:
    ftp = athlete.get("ftp")
    intensity = npower / ftp if npower is not None and ftp else None
    return {"if": intensity, "tss": 100 * power_s / 3600 * intensity**2 if intensity is not None else None}


def zone_times(power, hr, recording, boundaries: dict) -> dict:
    result = {}
    for name, values in (("power", power), ("hr", hr)):
        edges = boundaries[name]
        durations = zones(values, recording, edges) if edges else None
        result[f"{name}_zones_s"] = durations if durations and any(durations) else None
    return result


def recorded_zone_times(data: dict, boundaries: dict) -> dict:
    recording = np.diff(data["t"]) * (data["valid"] & ~data["paused"])
    return zone_times(data["power"], data["hr_i"], recording, boundaries)


def analyze(activity: FitActivity, p: Parameters, options: Geometry, athlete: dict) -> tuple:
    line = clean(activity)
    series, prepared = estimate(line, p)
    spatial, segments = profile(line.x["distance"], line.x["altitude"], line.t,
                                line.spatial_break, options)
    speed = (line.x["speed"][:-1] + line.x["speed"][1:]) / 2
    hr = line.x["heart_rate"][:-1]
    t = line.t
    data = {"t": t, **line.x, "speed_i": speed, "hr_i": hr,
            "valid": line.valid, "paused": line.paused, "moving": line.moving, **series}
    metrics = interval(data, p, athlete, t[0], t[-1])
    metrics["recorded_elapsed_s"] = sum(s.get("total_elapsed_time") or 0 for s in activity.sessions) or None
    metrics["recorded_timer_s"] = sum(s.get("total_timer_time") or 0 for s in activity.sessions) or None
    metrics["recorded_distance_m"] = sum(s.get("total_distance") or 0 for s in activity.sessions) or None
    metrics["ascent_m"] = sum(s["ascent_m"] for s in segments) if segments else None
    metrics["descent_m"] = sum(s["descent_m"] for s in segments) if segments else None
    metrics["uncertainty"] = sensitivity(line, series, prepared, p)
    for index, segment in enumerate(segments, 1):
        bounds = segment["start_t"], segment["end_t"]
        stats = interval(data, p, athlete, *bounds)
        keep = ("duration_s", "moving_s", "mean_speed_mps", "max_speed_mps", "hr_mean", "hr_max",
                "power_mean_w", "power_max_w", "power_curve", "np_w", "power_wkg", "work_kj",
                "kcal", "confidence", "power_source", "power_coverage")
        segment.update({key: stats[key] for key in keep})
        segment["number"] = index
        segment["vam_mh"] = (segment["ascent_m"] * 3600 / stats["moving_s"]
                             if segment["type"] == "uphill" and stats["moving_s"] else None)
    dt = np.diff(t)
    selected = np.isfinite(series["power"])
    cumulative_j = np.r_[0.0, np.cumsum(np.where(selected, series["power"] * dt, 0.0))]
    if p.energy_model == "gross":
        data["cumulative_kcal"] = cumulative_j / (4184 * p.efficiency)
    else:
        resting = p.resting_w * dt * (selected | line.paused)
        coast = p.coasting_w * dt * series["coasting"] * selected
        data["cumulative_kcal"] = (cumulative_j / p.incremental_efficiency +
                                   np.r_[0.0, np.cumsum(resting + coast)]) / 4184
    if not np.any(selected):
        data["cumulative_kcal"][:] = np.nan
    line.quality.update({
        "wind_assumed_zero": p.headwind_mps is None, "power_coverage": metrics["power_coverage"],
        "power_source": metrics["power_source"], "altitude_available": bool(segments),
    })
    if metrics["power_source"] in {"mixed", "measured"}:
        for label, watts in (("measured", series["measured"]), ("estimated", series["estimated"])):
            metrics[label + "_curve"] = window_stats(
                regular_runs(t, watts, line.valid & ~line.paused, t[0], t[-1]))[1]
    elif metrics["power_source"] == "estimated":
        metrics["estimated_curve"] = metrics["power_curve"]
    else:
        metrics["estimated_curve"] = {}
    return metrics, line.quality, spatial, segments, data


def interval(data: dict, p: Parameters, athlete: dict, start: float, stop: float) -> dict:
    all_t = data["t"]
    start = min(float(all_t[-1]), max(float(all_t[0]), start))
    stop = max(start, min(float(all_t[-1]), stop))
    left = max(0, int(np.searchsorted(all_t, start, side="right")) - 1)
    right = min(len(all_t) - 1, int(np.searchsorted(all_t, stop, side="left")))
    points, intervals = slice(left, right + 1), slice(left, right)
    return summary(
        all_t[points], data["distance"][points], data["speed_i"][intervals],
        data["hr_i"][intervals], data["valid"][intervals], data["paused"][intervals],
        data["moving"][intervals],
        {k: data[k][intervals] for k in ("power", "measured", "estimated", "confidence",
                                        "coasting", "recorded_coasting")},
        p, athlete, start, stop,
    )


def parameters(p: Parameters, g: Geometry, athlete: dict) -> dict:
    return {"physical": asdict(p), "geometry": asdict(g), "athlete": athlete}

import numpy as np
from scipy.optimize import lsq_linear

from .cleaning import runs

DURATIONS = (5, 15, 30, 60, 120, 180, 300, 600, 900, 1200, 1800, 2700, 3600, 5400, 7200)
POWER_ZONES = (.55, .75, .90, 1.05, 1.20, 1.50)
HR_ZONES = (.60, .70, .80, .90)


def integral_series(t: np.ndarray, watts: np.ndarray) -> np.ndarray:
    return np.r_[0, np.cumsum(watts * np.diff(t))]


def regular_runs(t: np.ndarray, watts: np.ndarray, selection: np.ndarray,
                 start: float, stop: float) -> list[np.ndarray]:
    arrays = []
    for left, right in runs(selection & np.isfinite(watts)):
        begin, end = max(t[left], start), min(t[right], stop)
        seconds = int(end - begin)
        if seconds < 1:
            continue
        edges = begin + np.arange(seconds + 1)
        cumulative = integral_series(t[left:right + 1], watts[left:right])
        arrays.append(np.diff(np.interp(edges, t[left:right + 1], cumulative)))
    return arrays


def window_stats(arrays: list[np.ndarray], minimum_np_s: int = 120,
                 durations: tuple[int, ...] = DURATIONS) -> tuple[float | None, dict[int, float]]:
    total, count, sample_count = 0.0, 0, 0
    curve = {}
    for data in arrays:
        sample_count += len(data)
        prefix = np.r_[0, np.cumsum(data)]
        for duration in tuple(dict.fromkeys((30, *durations))):
            if duration > len(data):
                continue
            mean = (prefix[duration:] - prefix[:-duration]) / duration
            if duration in durations:
                curve[duration] = max(curve.get(duration, 0), float(mean.max()))
            if duration == 30:
                total += float(np.power(mean, 4).sum())
                count += len(mean)
    return (total / count)**.25 if count and sample_count >= minimum_np_s else None, curve


def weight_mean(values: np.ndarray, dt: np.ndarray) -> float | None:
    known = (dt > 0) & np.isfinite(values)
    return float(np.average(values[known], weights=dt[known])) if np.any(known) else None


def maximum(values: np.ndarray, dt: np.ndarray) -> float | None:
    known = (dt > 0) & np.isfinite(values)
    return float(values[known].max()) if np.any(known) else None


def zones(values: np.ndarray, seconds: np.ndarray, edges: tuple) -> list[float]:
    known = np.isfinite(values) & (seconds > 0)
    index = np.searchsorted(edges, values[known], side="left")
    return np.bincount(index, weights=seconds[known], minlength=len(edges) + 1).tolist()


def zone_boundaries(athlete: dict) -> dict[str, tuple[float, ...] | None]:
    ftp = athlete.get("ftp")
    mode = athlete.get("hr_zone_mode", "max")
    maximum = athlete.get("hr_threshold" if mode == "threshold" else "hr_max")
    base = athlete.get("hr_rest") if mode == "reserve" else 0
    return {
        "power": tuple(ftp * edge for edge in athlete.get("power_zone_edges", POWER_ZONES)) if ftp else None,
        "hr": tuple(base + (maximum - base) * edge for edge in athlete.get("hr_zone_edges", HR_ZONES))
        if maximum and base is not None and maximum > base else None,
    }


def critical_power(efforts: list[tuple[float, float]]) -> dict | None:
    if len({t for t, _ in efforts if 120 <= t <= 1200}) < 3:
        return None
    times, watts = np.asarray([(t, w) for t, w in efforts if 120 <= t <= 1200]).T
    if times.max() - times.min() < 240 or watts[np.argmin(times)] <= watts[np.argmax(times)]:
        return None
    matrix = np.column_stack((np.ones(len(times)), 1000 / times))
    fit = lsq_linear(matrix, watts, bounds=([0, 0], [np.inf, np.inf]))
    if not fit.success or np.any(fit.x < 1e-6):
        return None
    return {"cp_w": float(fit.x[0]), "w_prime_j": float(fit.x[1] * 1000),
            "rmse_w": float(np.sqrt(np.mean((matrix @ fit.x - watts)**2)))}


def curve_ftp_proxy(curve: dict[int, float]) -> float | None:
    """Experimental 40-minute proxy from a long-duration power-law fit."""
    candidates = [(seconds, watts) for seconds, watts in curve.items()
                  if 900 <= seconds <= 3600 and watts > 0]
    if len(candidates) < 3 or max(t for t, _ in candidates) < 2400:
        return None
    seconds, watts = np.asarray(candidates).T
    slope, intercept = np.polyfit(np.log(seconds), np.log(watts), 1)
    if slope > .02 or slope < -.7:
        return None
    return float(np.exp(intercept + slope * np.log(2400)))


def decoupling(power, hr, dt, begin, end, start, stop) -> float | None:
    known = (dt > 0) & np.isfinite(power) & np.isfinite(hr)
    if dt[known].sum() < 1200 or dt[known].sum() < .85 * (stop - start):
        return None
    p_mean = weight_mean(power[known], dt[known])
    cv = np.sqrt(np.average((power[known] - p_mean)**2, weights=dt[known])) / max(1, p_mean)
    if p_mean < 30 or cv > .18:
        return None
    center = (start + stop) / 2
    first = np.maximum(0, np.minimum(end, center) - np.maximum(begin, start)) * known
    last = np.maximum(0, np.minimum(end, stop) - np.maximum(begin, center)) * known
    hr1, hr2 = weight_mean(hr, first), weight_mean(hr, last)
    p1, p2 = weight_mean(power, first), weight_mean(power, last)
    if hr1 and hr2 and p1 and p2 is not None:
        return 100 * (1 - (p2 / hr2) / (p1 / hr1))
    return None

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d


@dataclass(frozen=True)
class Geometry:
    step_m: float = 10
    before_m: float = 50
    after_m: float = 50
    change_pp: float = 3
    flat_pct: float = 1.5
    persistence_m: float = 50
    min_segment_m: float = 100
    max_interpolation_m: float = 150
    hysteresis_pp: float = 0.4


def grade_from_surface(dh: np.ndarray, distance: np.ndarray) -> np.ndarray:
    horizontal = np.sqrt(np.maximum(distance**2 - dh**2, 0))
    return np.divide(100 * dh, horizontal, out=np.full_like(dh, np.nan, dtype=float),
                     where=horizontal > 0)


def profile(distance: np.ndarray, elevation: np.ndarray, t: np.ndarray,
            breaks: np.ndarray, options: Geometry) -> tuple[dict, list[dict]]:
    output = {"m": [], "alt": [], "gradient": [], "t": []}
    if not len(t):
        return output, []
    edges = np.r_[0, np.flatnonzero(breaks) + 1, len(t)]
    segments = []
    for start, end in zip(edges[:-1], edges[1:]):
        valid = np.isfinite(distance[start:end]) & np.isfinite(elevation[start:end])
        indexes = np.flatnonzero(valid) + start
        if len(indexes) < 2:
            continue
        indexes = indexes[np.r_[True, np.diff(distance[indexes]) > 0]]
        if len(indexes) < 2:
            continue
        large = np.flatnonzero(np.diff(distance[indexes]) > options.max_interpolation_m) + 1
        for group in np.split(indexes, large):
            if len(group) < 2:
                continue
            d, h, times = distance[group], elevation[group], t[group]
            grid = np.r_[np.arange(d[0], d[-1], options.step_m), d[-1]]
            if len(grid) + len(output["m"]) > 400_000:
                raise ValueError("El paso espacial genera más de 400 000 puntos.")
            regular = np.interp(grid, d, h)
            if len(grid) >= 5:
                regular = uniform_filter1d(median_filter(regular, size=3, mode="nearest"),
                                           size=3, mode="nearest")
            time = np.interp(grid, d, times)
            index = np.arange(len(grid))
            back = np.maximum(index - max(1, round(options.before_m / options.step_m)), 0)
            fore = np.minimum(index + max(1, round(options.after_m / options.step_m)), len(grid) - 1)
            before = grade_from_surface(regular - regular[back], grid - grid[back])
            after = grade_from_surface(regular[fore] - regular, grid[fore] - grid)
            grade = grade_from_surface(regular[fore] - regular[back], grid[fore] - grid[back])
            if output["m"]:
                for series in output.values():
                    series.append(None)
            for key, values in zip(output, (grid, regular, grade, time)):
                output[key].extend(float(value) if np.isfinite(value) else None for value in values)
            segments.extend(classify(grid, regular, time, grade, before, after, options))
    return output, segments


def classify(grid, height, times, grade, before, after, options: Geometry) -> list[dict]:
    enter = options.flat_pct
    leave = max(0.0, enter - options.hysteresis_pp)
    state = 0
    start = 0
    candidate, pending = 0, 0
    pieces = []
    for index, slope in enumerate(np.nan_to_num(grade)):
        target = 1 if slope >= enter else -1 if slope <= -enter else 0
        if state and slope * state >= leave:
            target = state
        if target == state:
            candidate = state
            continue
        if target != candidate:
            candidate, pending = target, index
        if grid[index] - grid[pending] >= options.persistence_m:
            if pending > start:
                pieces.append((start, pending, state))
            start, state = pending, candidate
    pieces.append((start, len(grid) - 1, state))
    merged = []
    for l, r, label in pieces:
        if merged and (label == merged[-1][2] or grid[r] - grid[l] < options.min_segment_m):
            first, _, prior = merged[-1]
            merged[-1] = first, r, prior
        else:
            merged.append((l, r, label))
    if len(merged) > 1 and grid[merged[0][1]] - grid[0] < options.min_segment_m:
        merged[0:2] = [(0, merged[1][1], merged[1][2])]
    difference = after - before
    changes = []
    active = 0
    for i, delta in enumerate(np.r_[np.nan_to_num(difference), 0]):
        sign = 1 if delta >= options.change_pp else -1 if delta <= -options.change_pp else 0
        if active and active != sign and grid[i - 1] - grid[first_change] + options.step_m >= options.persistence_m:
            changes.append(peak)
        if sign and sign != active:
            first_change = peak = i
        if sign and abs(delta) > abs(difference[peak]):
            peak = i
        active = sign
    result = []
    change_index = 0
    for l, r, label in merged:
        if r <= l:
            continue
        h, g = height[l:r + 1], grade[l:r + 1]
        net, length = float(h[-1] - h[0]), float(grid[r] - grid[l])
        uphill = float(np.maximum(np.diff(h), 0).sum())
        downhill = float(np.maximum(-np.diff(h), 0).sum())
        finite = g[np.isfinite(g)]
        internal = []
        while change_index < len(changes) and changes[change_index] < r:
            i = changes[change_index]
            change_index += 1
            if i > l:
                internal.append({"distance_m": float(grid[i]), "timestamp": float(times[i]),
                                 "before_pct": float(before[i]), "after_pct": float(after[i])})
        mean_grade = float(grade_from_surface(np.array([net]), np.array([length]))[0])
        result.append({"type": {1: "uphill", 0: "flat", -1: "downhill"}[label],
                       "start_m": float(grid[l]), "end_m": float(grid[r]), "length_m": length,
                       "start_t": float(times[l]), "end_t": float(times[r]),
                       "alt_start_m": float(h[0]), "alt_end_m": float(h[-1]),
                       "alt_min_m": float(h.min()), "alt_max_m": float(h.max()),
                       "net_m": net, "ascent_m": uphill, "descent_m": downhill,
                       "grade_pct": mean_grade if np.isfinite(mean_grade) else None,
                       "max_grade_pct": float(finite.min() if label == -1 else finite.max()) if len(finite) else None,
                       "changes": internal})
    return result

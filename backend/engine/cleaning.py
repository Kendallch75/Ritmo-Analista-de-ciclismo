from dataclasses import dataclass

import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d

from .fit import FIELDS, FitActivity

MAX_GAP_S = 15
MAX_SPEED_MPS = 40
MOVING_MPS = 0.5


@dataclass
class Timeline:
    t: np.ndarray
    x: dict[str, np.ndarray]
    dt: np.ndarray
    valid: np.ndarray
    paused: np.ndarray
    moving: np.ndarray
    spatial_break: np.ndarray
    quality: dict


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return list(zip(edges[::2], edges[1::2]))


def fill_short(t: np.ndarray, signal: np.ndarray, max_seconds: float = 8) -> int:
    count = 0
    for l, r in runs(~np.isfinite(signal)):
        if l and r < len(t) and t[r] - t[l - 1] <= max_seconds:
            signal[l:r] = np.interp(t[l:r], [t[l - 1], t[r]], [signal[l - 1], signal[r]])
            count += r - l
    return count


def smooth(t: np.ndarray, signal: np.ndarray, links: np.ndarray,
           window_s: int) -> np.ndarray:
    result = signal.copy()
    valid = np.isfinite(signal)
    starts = valid & ~np.r_[False, links & valid[:-1]]
    stops = valid & ~np.r_[links & valid[1:], False]
    for l, r in zip(np.flatnonzero(starts), np.flatnonzero(stops) + 1):
        if r - l >= 3:
            grid = np.arange(t[l], t[r - 1] + 1)
            regular = np.interp(grid, t[l:r], signal[l:r])
            filtered = uniform_filter1d(median_filter(regular, size=3, mode="nearest"),
                                        size=window_s, mode="nearest")
            result[l:r] = np.interp(t[l:r], grid, filtered)
    return result


def geodesic_m(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    lat, lon = np.radians(lat), np.radians(lon)
    half = np.sin(np.diff(lat) / 2)**2 + np.cos(lat[1:]) * np.cos(lat[:-1]) * (
        np.sin(np.diff(lon) / 2)**2)
    return 12_742_017.6 * np.arcsin(np.sqrt(np.clip(half, 0, 1)))


def clean(activity: FitActivity) -> Timeline:
    records: dict[float, dict] = {}
    for row in activity.records:
        item = records.setdefault(row["timestamp"], {})
        item.update({key: row[key] for key in FIELDS if row.get(key) is not None and key not in item})
    t = np.asarray(sorted(records), dtype=float)
    x = {key: np.asarray([records[stamp].get(key, np.nan) for stamp in t], dtype=float)
         for key in FIELDS}
    dt = np.diff(t)
    quality = {"samples": len(t), "duplicates": len(activity.records) - len(t),
               "large_gaps": int(np.sum(dt > MAX_GAP_S))}
    ranges = {"latitude": (-90, 90), "longitude": (-180, 180), "altitude": (-500, 9000),
              "speed": (0, MAX_SPEED_MPS), "heart_rate": (25, 250),
              "cadence": (0, 250), "power": (0, np.inf), "distance": (0, np.inf)}
    for field, (lo, hi) in ranges.items():
        signal = x[field]
        bad = np.isfinite(signal) & ((signal < lo) | (signal > hi))
        quality[f"invalid_{field}"] = int(bad.sum())
        signal[bad] = np.nan
    lat, lon = x["latitude"], x["longitude"]
    invalid_position = ~np.isfinite(lat) | ~np.isfinite(lon) | ((lat == 0) & (lon == 0))
    lat[invalid_position] = lon[invalid_position] = np.nan
    gps = geodesic_m(lat, lon)
    raw_delta = np.diff(x["distance"])
    quality["distance_repeats"] = int(np.sum(raw_delta == 0))
    raw_ok = (raw_delta >= 0) & (raw_delta <= MAX_SPEED_MPS * dt + 3)
    gps_bad = gps > MAX_SPEED_MPS * dt + 12
    quality["gps_jumps"] = int(gps_bad.sum())
    gps[gps_bad] = np.nan
    bad_points = np.r_[False, gps_bad] & np.r_[gps_bad, False]
    bad_points |= np.r_[False, gps_bad] & (np.r_[gps_bad, False] | np.r_[np.isnan(gps), True])
    lat[bad_points] = lon[bad_points] = np.nan
    paired_speed = (x["speed"][1:] + x["speed"][:-1]) / 2
    valid = dt <= MAX_GAP_S
    paused = np.zeros(len(dt), dtype=bool)
    events = sorted(activity.events, key=lambda e: e["timestamp"])
    event_times, states = [], []
    for event in events:
        if event.get("event_type") in {"start", "stop", "stop_all", "stop_disable", "stop_disable_all"}:
            event_times.append(event["timestamp"])
            states.append(event["event_type"] != "start")
    if event_times:
        mid = t[:-1] + dt / 2
        at = np.searchsorted(event_times, mid, side="right") - 1
        paused = (at >= 0) & np.asarray(states)[np.maximum(at, 0)]
        starts = np.searchsorted(event_times, t[:-1], side="right")
        stops = np.searchsorted(event_times, t[1:], side="left")
        mixed = starts < stops
        valid &= ~mixed
        quality["timer_transitions_inside_intervals"] = int(mixed.sum())
    speed_distance = np.where(valid & ~paused, paired_speed * dt, np.nan)
    delta = np.where(raw_ok, raw_delta, np.where(np.isfinite(gps), gps, speed_distance))
    delta[paused & ~raw_ok] = 0
    disconnected = ~np.isfinite(delta) | ~valid
    quality["distance_discontinuities"] = int(np.sum(np.isfinite(raw_delta) & ~raw_ok))
    if np.any(np.isfinite(delta)) or np.any(np.isfinite(x["distance"])):
        x["distance"] = np.r_[0.0, np.cumsum(np.nan_to_num(delta))]
    fallback_speed = np.where(valid & ~paused, delta / dt, np.nan)
    if len(t) > 1:
        point_speed = np.r_[fallback_speed, fallback_speed[-1]]
        x["speed"] = np.where(np.isfinite(x["speed"]), x["speed"], point_speed)
    alt = x["altitude"]
    if len(t) > 2:
        center = (alt[:-2] + alt[2:]) / 2
        spike = np.abs(alt[1:-1] - center) > np.maximum(18, 3 * (t[2:] - t[:-2]))
        spike &= np.abs(alt[:-2] - alt[2:]) < 12
        alt[1:-1][spike] = np.nan
        quality["altitude_spikes"] = int(spike.sum())
    for field in ("altitude", "speed", "heart_rate"):
        quality[f"filled_{field}"] = fill_short(t, x[field])
    if event_times:
        moving = valid & ~paused & (
            (np.nan_to_num((x["speed"][1:] + x["speed"][:-1]) / 2) >= MOVING_MPS)
            | (np.nan_to_num(fallback_speed) >= MOVING_MPS))
    else:
        moving = valid & (
            (np.nan_to_num((x["speed"][1:] + x["speed"][:-1]) / 2) >= MOVING_MPS)
            | (np.nan_to_num(fallback_speed) >= MOVING_MPS))
    quality["paused_s"] = float(dt[paused].sum())
    for field in FIELDS:
        quality[f"{field}_coverage"] = float(np.isfinite(x[field]).mean())
    return Timeline(t, x, dt, valid, paused, moving, disconnected | gps_bad, quality)

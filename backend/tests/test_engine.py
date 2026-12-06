from datetime import date, timedelta

import numpy as np
import pytest

from engine.analysis import analyze, interval
from engine.calibration import calibrate
from engine.climbs import climb_category, climbs_from_segments
from engine.fit import FitActivity, read_fit
from engine.geography import Geometry, profile
from engine.load_calibration import fit_load_conversion
from engine.performance import critical_power, curve_ftp_proxy, regular_runs, window_stats
from engine.physics import Parameters, air_density, components
from engine.training import daily_series, monotony, recommendation

from conftest import sample_fit


def comp(v0=10, v1=10, h=0, dt=1, altitude=0, **kwargs):
    return {k: float(v[0]) for k, v in components(np.array([v0], dtype=float), np.array([v1], dtype=float),
        np.array([h], dtype=float), np.array([dt], dtype=float), np.array([altitude], dtype=float),
        Parameters(**kwargs)).items()}


def test_physics_components():
    g, mass, speed = 9.80665, 72, 10
    flat = comp()
    assert flat["gravity"] == 0
    assert flat["rolling"] == pytest.approx(.004 * mass * g * speed)
    assert flat["aero"] == pytest.approx(.5 * 1.225 * .32 * speed**3)
    assert flat["estimated"] == pytest.approx((flat["rolling"] + flat["aero"]) / .97)
    assert comp(v0=0, v1=0)["estimated"] == 0
    assert comp(h=1)["gravity"] == pytest.approx(mass * g)
    assert comp(h=-1)["wheel"] < 0 and comp(h=-1)["estimated"] == 0
    assert comp(v0=4, v1=8, dt=2, inertia_kg=2)["acceleration"] == pytest.approx(.5 * 74 * 48 / 2)
    assert comp(v0=8, v1=4, dt=2)["acceleration"] < 0
    assert comp(headwind_mps=3)["aero"] > flat["aero"] > comp(headwind_mps=-3)["aero"]
    assert comp(headwind_mps=-15)["aero"] < 0
    assert comp(altitude=2000)["aero"] < flat["aero"]
    assert comp(cda=.4)["aero"] > flat["aero"]
    assert comp(crr=.01)["rolling"] > flat["rolling"]
    assert comp(body_kg=75, h=1)["gravity"] > comp(h=1)["gravity"]
    assert air_density(np.array([0]), Parameters(pressure_pa=100000, ambient_c=25)) == pytest.approx(1.16843, rel=1e-4)


@pytest.mark.parametrize(("score", "category"), [
    (1500, "minor"), (8000, "minor"), (8001, "4"), (16001, "3"),
    (32001, "2"), (64001, "1"), (80001, "HC"),
])
def test_climb_categories(score, category):
    assert climb_category(score) == category


def test_climb_groups_short_lull_and_uses_segment_energy():
    def segment(key, start, end, bottom, top, terrain, kcal, lag=0):
        net = top - bottom
        return {"id": key, "start_m": start, "end_m": end, "start_t": start + lag, "end_t": end + lag,
                "alt_start_m": bottom, "alt_end_m": top, "net_m": net, "type": terrain,
                "max_grade_pct": 10, "grade_pct": 100 * net / (end - start),
                "ascent_m": max(0, net), "descent_m": max(0, -net), "kcal": kcal,
                "work_kj": kcal * .9, "moving_s": end - start}

    segments = [segment(1, 0, 800, 100, 180, "uphill", 50),
                segment(2, 800, 950, 180, 170, "downhill", 3),
                segment(3, 950, 1800, 170, 265, "uphill", 60),
                segment(4, 1800, 2600, 265, 325, "uphill", 40, lag=12),
                segment(5, 2600, 4000, 325, 310, "downhill", 4, lag=12),
                segment(6, 4000, 4400, 310, 340, "uphill", 20, lag=12)]
    first, second = climbs_from_segments(segments)
    assert (first["id"], first["end_m"], first["category"]) == (1, 1800, "3")
    assert first["ascent_m"] == 175
    assert first["net_m"] == 165
    assert first["kcal"] == 113
    assert (second["id"], second["length_m"], second["category"]) == (4, 800, "minor")
    assert climbs_from_segments([segment(7, 0, 1200, 100, 120, "uphill", 30)]) == []


def test_peloton_reduces_only_aerodynamic_resistance():
    movement = {"v0": 8, "v1": 10, "h": .5, "dt": 2, "headwind_mps": 2}
    solo = comp(**movement)
    peloton = comp(context="group", drafting_reduction=.25, **movement)
    assert peloton["aero"] == pytest.approx(solo["aero"] * .75)
    for key in ("gravity", "rolling", "acceleration"):
        assert peloton[key] == pytest.approx(solo[key])
    assert solo["estimated"] - peloton["estimated"] == pytest.approx(solo["aero"] * .25 / .97)
    assert comp(context="group", **movement) == pytest.approx(solo)
    assert comp(context="solo", drafting_reduction=.25, **movement) == pytest.approx(solo)


def test_interval_integration_and_missing_support(tmp_path):
    path = tmp_path / "record.fit"
    path.write_bytes(sample_fit(power=True, heart=False, irregular=True, length=7200))
    fit = read_fit(path)
    p = Parameters()
    profile_opts = {"ftp": 200}
    metrics, quality, _, _, data = analyze(fit, p, Geometry(), profile_opts)
    assert quality["cadence_coverage"] == quality["heart_rate_coverage"] == 0
    assert metrics["power_source"] == "measured"
    assert metrics["np_w"] == pytest.approx(200)
    assert metrics["tss"] == pytest.approx(200)
    assert metrics["work_kj"] == pytest.approx(1440)
    assert metrics["kcal"] == pytest.approx(1440000 / (4184 * .22))
    assert metrics["trimp"] is None
    hour = interval(data, p, profile_opts, data["t"][0], data["t"][0] + 3600)
    assert hour["tss"] == pytest.approx(100)


def test_crc_and_pause_no_bridge(tmp_path):
    path = tmp_path / "pause.fit"
    data = sample_fit(pause=True, irregular=True)
    path.write_bytes(data)
    fit = read_fit(path)
    metrics, quality, _, _, timeline = analyze(fit, Parameters(), Geometry(), {})
    assert len(fit.events) == 3
    assert quality["paused_s"] == 30
    assert metrics["power_source"] == "estimated"
    assert np.isnan(timeline["power"][timeline["paused"]]).all()
    corrupted = bytearray(data)
    corrupted[-4] ^= 1
    path.write_bytes(corrupted)
    with pytest.raises(ValueError):
        read_fit(path)


def test_window_mean_on_irregular_data_and_large_gaps():
    ticks = np.array([0, 2, 5, 90, 95], dtype=float)
    watts = np.array([100, 200, np.nan, 300], dtype=float)
    samples = regular_runs(ticks, watts, np.ones(4, dtype=bool), 0, 95)
    assert [len(row) for row in samples] == [5, 5]
    assert samples[0].mean() == 160
    npower, curve = window_stats(samples, durations=(5, 30))
    assert npower is None and curve == {5: 300}


def test_spatial_long_ride_and_gradient_change():
    distance = np.arange(0., 150_001., 5.)
    rise = np.minimum(distance, 500) * .03 + np.maximum(0, np.minimum(distance, 1200) - 500) * .10
    rise += np.maximum(0, np.minimum(distance, 2500) - 1700) * -.05
    for step in (5, 10, 20):
        spatial, segments = profile(distance, rise, 1_700_000_000 + distance / 5,
                                    np.zeros(len(distance) - 1, dtype=bool), Geometry(step_m=step))
        assert len(spatial["m"]) == 150_000 // step + 1
        assert [s["type"] for s in segments[:3]] == ["uphill", "flat", "downhill"]
        assert segments[0]["changes"]
        assert any(change["after_pct"] - change["before_pct"] > 3 for change in segments[0]["changes"])


def test_quality_with_bad_positions_timestamps_and_distance():
    t0 = 1_700_000_000
    rows = [{"timestamp": t0 + i, "distance": 5*i, "speed": 5, "altitude": 120,
             "heart_rate": 141, "latitude": 9.9 + .00004*i, "longitude": -84.1}
            for i in list(range(150)) + list(range(190, 300))]
    rows[20]["latitude"] = 22
    rows[28]["latitude"] = 111
    rows[35]["distance"] = 9000
    rows[40]["altitude"] = 400
    rows[53]["heart_rate"] = 400
    rows.append(dict(rows[45]))
    metrics, quality, _, _, timeline = analyze(FitActivity(rows, [], [], []), Parameters(), Geometry(), {})
    assert quality["gps_jumps"] >= 1 and quality["invalid_latitude"] == 1
    assert quality["duplicates"] == quality["large_gaps"] == quality["altitude_spikes"] == 1
    assert quality["distance_discontinuities"] == 2
    assert quality["invalid_heart_rate"] == 1
    assert metrics["power_coverage"] < .95
    assert np.count_nonzero(~timeline["valid"]) == 1


def test_training_dates_and_monotony():
    today = date(2025, 1, 1)
    rows = daily_series(today, today + timedelta(days=4), {today: 100, today + timedelta(days=3): 50},
                        {today + timedelta(days=2)})
    assert rows[0]["ctl"] == pytest.approx(100/42)
    assert rows[0]["atl"] == pytest.approx(100/7)
    assert rows[1]["status"] == "missing" and rows[1]["ctl"] == rows[0]["ctl"]
    assert rows[2]["status"] == "rest" and rows[2]["ctl"] < rows[1]["ctl"]
    assert rows[3]["tsb"] == pytest.approx(rows[2]["ctl"] - rows[2]["atl"])
    repeated = daily_series(today, today + timedelta(days=41),
                            {today + timedelta(days=i): 50 for i in range(42)}, set())
    assert repeated[-1]["ctl"] == pytest.approx(50 * (1 - (41 / 42)**42))
    assert repeated[-1]["atl"] == pytest.approx(50 * (1 - (6 / 7)**42))
    assert monotony([50] * 7) == {"monotony": None, "strain": None}
    assert monotony([10, 20, 30])["strain"] > 0
    assert recommendation(rows, [], {"illness": True}, [], "tss_estimated", [-30, -15, -5, 5, 25])["title"] == "Descanso"


def test_critical_power_sufficient_distinct_efforts():
    result = critical_power([(t, 250 + 18000 / t) for t in (120, 360, 720)])
    assert result["cp_w"] == pytest.approx(250)
    assert result["w_prime_j"] == pytest.approx(18000)
    assert critical_power([(120, 250), (360, 230)]) is None


def test_calibration_recovers_known_coefficients():
    speeds = np.linspace(5, 14, 250)
    matrix = np.column_stack((.5 * 1.2 * speeds**3, 72 * 9.8 * speeds))
    constants = np.zeros(len(speeds))
    actual = matrix @ np.array([.29, .005])
    row = (matrix, constants, actual, np.ones(len(speeds)), speeds, constants, np.arange(len(speeds)), np.tile([.29, .005], (len(speeds), 1)))
    result = calibrate([row], [row], ["cda", "crr"], True)
    assert result["parameters"] == pytest.approx({"cda": .29, "crr": .005})
    assert result["validation"]["rmse_w"] < .001
    only_cda = calibrate([row], [row], ["cda"], False)
    assert only_cda["parameters"] == pytest.approx({"cda": .29})


def test_load_conversion_uses_separate_validation():
    paired = [(float(i), float(i) * 1.5) for i in range(10, 30)]
    result = fit_load_conversion(paired)
    assert result["factor"] == pytest.approx(1.5)
    assert result["validation_count"] == 5
    assert result["validation_rmse"] < .001
    with pytest.raises(ValueError):
        fit_load_conversion(paired[:10])


def test_ftp_proxy_requires_long_duration_data():
    assert curve_ftp_proxy({900: 270, 1200: 260}) is None
    curve = {seconds: 300 * (seconds / 900)**-.1 for seconds in [900, 1200, 1800, 2700, 3600]}
    assert curve_ftp_proxy(curve) == pytest.approx(300 * (2400 / 900)**-.1)

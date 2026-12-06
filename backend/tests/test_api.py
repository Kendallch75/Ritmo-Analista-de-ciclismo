import hashlib
from datetime import UTC, datetime, time, timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from cycling.models import Activity, AnalysisVersion
from cycling.services import claim_job, ensure_defaults, process_job
from conftest import sample_fit


pytestmark = pytest.mark.django_db


def import_data(client, payload):
    file = SimpleUploadedFile("recorrido.fit", payload, content_type="application/octet-stream")
    response = client.post("/api/activities/import/", {"files": [file]})
    assert response.status_code == 202
    return response.json()["imports"][0]


def finish_job():
    job = claim_job()
    assert job is not None
    process_job(job)
    job.refresh_from_db()
    return job


def test_full_fit_flow_history_and_duplicates(client, storage, fit_bytes):
    ensure_defaults()
    imported = import_data(client, fit_bytes)
    activity = imported["activity_id"]
    assert not imported["duplicate"]
    assert import_data(client, fit_bytes)["duplicate"]
    assert Activity.objects.count() == 1
    assert (storage / "fit" / (hashlib.sha256(fit_bytes).hexdigest() + ".fit")).read_bytes() == fit_bytes

    job = finish_job()
    assert job.state == "completed", job.error
    data = client.get(f"/api/activities/{activity}/metrics/").json()
    original = data["id"]
    assert data["snapshot"]["athlete"]["body_kg"] == 62
    assert data["quality"]["cadence_coverage"] == 0
    assert data["metrics"]["power_source"] == "estimated"
    assert client.get(f"/api/activities/{activity}/segments/").json()
    assert client.get("/api/segments/").json()["count"] > 0
    samples = client.get(f"/api/activities/{activity}/records/?limit=125").json()
    assert len(samples["temporal"]["power"]) <= 125
    assert not any(value is not None for value in samples["temporal"]["cadence"])
    stats = client.get(f"/api/activities/{activity}/interval/?domain=distance&start=100&end=500").json()
    assert stats["metrics"]["distance_m"] == pytest.approx(400)
    assert client.get(f"/api/activities/{activity}/file/").status_code == 200
    assert client.post("/api/athletes/metrics/", {"effective_on": "2020-01-01", "body_kg": 75,
                       "ftp": 195, "efficiency": .22}, content_type="application/json").status_code == 201
    assert client.get(f"/api/activities/{activity}/metrics/").json()["snapshot"]["athlete"]["body_kg"] == 62
    assert client.post(f"/api/activities/{activity}/reanalyze/", {"refresh_athlete": True},
                       content_type="application/json").status_code == 202
    assert finish_job().state == "completed"
    assert AnalysisVersion.objects.count() == 2
    assert client.get(f"/api/activities/{activity}/metrics/?version={original}").json()["snapshot"]["athlete"]["body_kg"] == 62
    assert client.get(f"/api/activities/{activity}/metrics/").json()["snapshot"]["athlete"]["body_kg"] == 75


def test_import_raises_ftp_and_custom_zones_match_current_and_saved_ranges(client, storage):
    ensure_defaults()
    today = timezone.localdate()
    midday = timezone.make_aware(datetime.combine(today, time(12)))
    start = int((midday - datetime(1989, 12, 31, tzinfo=UTC)).total_seconds())
    settings_url = "/api/settings/"
    profile_url = "/api/athletes/metrics/"
    assert client.post(profile_url, {"effective_on": today.isoformat(), "body_kg": 70, "efficiency": .23,
                       "ftp": 185, "hr_max": 200, "hr_rest": 50, "note": "Prueba del ciclista"},
                       content_type="application/json").status_code == 201
    initial = {"power_zone_edges": [.5, .7, .9, 1.1, 1.3, 1.5], "hr_zone_mode": "reserve", "hr_zone_edges": [.5, .7, .9]}
    assert client.patch(settings_url, initial, content_type="application/json").status_code == 200
    assert client.patch(settings_url, {"power_zone_edges": [.5, .7, .7, 1.1, 1.3, 1.5]},
                        content_type="application/json").status_code == 400

    activity = import_data(client, sample_fit(power=True, length=1200, start=start))["activity_id"]
    job = finish_job()
    assert job.state == "completed", job.error
    snapshot = client.get(profile_url).json()[0]
    assert snapshot["ftp"] == 190
    assert snapshot["note"] == "Prueba del ciclista"
    assert snapshot["body_kg"] == 70
    base = f"/api/activities/{activity}"
    saved = client.get(f"{base}/metrics/").json()
    assert saved["snapshot"]["athlete"]["ftp"] == 190
    assert saved["metrics"]["if"] == pytest.approx(200 / 190)
    assert saved["zone_edges"]["power"][:2] == pytest.approx([95, 133])
    assert saved["zone_edges"]["hr"] == pytest.approx([125, 155, 185])
    assert saved["metrics"]["power_zones_s"][3] == pytest.approx(1200)
    assert saved["metrics"]["hr_zones_s"][1] == pytest.approx(1200)

    updated = {"power_zone_edges": [.5, .7, .9, 1.05, 1.3, 1.5], "hr_zone_edges": [.5, .6]}
    assert client.patch(settings_url, updated, content_type="application/json").status_code == 200
    dashboard = client.get("/api/training/dashboard/").json()
    assert dashboard["zone_edges"]["power"][3] == pytest.approx(199.5)
    assert dashboard["zone_edges"]["hr"] == pytest.approx([125, 140])
    assert dashboard["week"]["power_zones_s"][4] == pytest.approx(1200)
    assert dashboard["week"]["hr_zones_s"][2] == pytest.approx(1200)
    assert client.get(f"{base}/metrics/").json() == saved

    for ride in (sample_fit(power=True, start=start + 3600, watts=300, length=1199),
                 sample_fit(power=True, start=start + 7200, watts=195, length=1200)):
        import_data(client, ride)
        assert finish_job().state == "completed"
        assert client.get(profile_url).json()[0]["ftp"] == 190

    assert client.patch(settings_url, {"ftp_factor": 1}, content_type="application/json").status_code == 200
    assert client.post(f"{base}/reanalyze/", {"refresh_athlete": True}, content_type="application/json").status_code == 202
    assert finish_job().state == "completed"
    assert client.get(profile_url).json()[0]["ftp"] == 190
    assert client.get(f"{base}/metrics/").json()["zone_edges"] == dashboard["zone_edges"]


def test_first_ftp_can_come_from_estimated_power_on_historical_fit(client, storage):
    ensure_defaults()
    activity = import_data(client, sample_fit(length=1200))["activity_id"]
    job = finish_job()
    assert job.state == "completed", job.error
    saved = client.get(f"/api/activities/{activity}/metrics/").json()
    history = client.get("/api/athletes/metrics/").json()[0]
    assert history["effective_on"] == saved["snapshot"]["athlete"]["effective_on"]
    assert history["note"] == "FTP automático · 20 min estimados"
    assert history["ftp"] == round(saved["metrics"]["estimated_curve"]["1200"] * .95, 1)
    assert sum(saved["metrics"]["power_zones_s"]) == pytest.approx(1200)


@pytest.mark.parametrize("measured", [False, True])
def test_reanalyze_peloton_preserves_original_and_measured_power(client, storage, measured):
    ensure_defaults()
    activity = import_data(client, sample_fit(power=measured))["activity_id"]
    first = finish_job()
    assert first.state == "completed", first.error
    base = f"/api/activities/{activity}"
    initial = client.get(f"{base}/metrics/").json()
    response = client.post(f"{base}/reanalyze/", {"physical": {"context": "group", "drafting_reduction": .96}},
                           content_type="application/json")
    assert response.status_code == 400
    response = client.post(f"{base}/reanalyze/", {"physical": {"context": "group", "drafting_reduction": .25}},
                           content_type="application/json")
    assert response.status_code == 202
    job = finish_job()
    assert job.state == "completed", job.error
    latest = client.get(f"{base}/metrics/").json()
    assert latest["snapshot"]["physical"]["context"] == "group"
    assert latest["snapshot"]["physical"]["drafting_reduction"] == .25
    assert latest["snapshot"]["physical"]["cda"] == initial["snapshot"]["physical"]["cda"]
    assert latest["metrics"]["distance_m"] == initial["metrics"]["distance_m"]
    assert client.get(f"{base}/metrics/?version={initial['id']}").json() == initial
    old_aero = client.get(f"{base}/records/?version={initial['id']}").json()["temporal"]["aero"]
    new_aero = client.get(f"{base}/records/").json()["temporal"]["aero"]
    assert max(filter(None, new_aero)) == pytest.approx(max(filter(None, old_aero)) * .75)
    if measured:
        assert latest["metrics"]["power_mean_w"] == initial["metrics"]["power_mean_w"] == 200
    else:
        assert latest["metrics"]["power_mean_w"] < initial["metrics"]["power_mean_w"]
        assert latest["metrics"]["uncertainty"]["sensitivity_kj"]["rebufo"] > 0
    response = client.post(f"{base}/reanalyze/", {"configuration_id": 1}, content_type="application/json")
    assert response.status_code == 202
    assert finish_job().state == "completed"
    saved = client.get(f"{base}/metrics/").json()
    assert saved["snapshot"]["physical"]["context"] == "group"
    assert saved["snapshot"]["physical"]["drafting_reduction"] == .25


def test_failed_fit_preserved_and_can_retry(client, storage):
    ensure_defaults()
    payload = b"malformed-fitness-file"
    entry = import_data(client, payload)
    job = finish_job()
    assert job.state == "failed"
    assert job.error.startswith("El archivo FIT")
    assert AnalysisVersion.objects.count() == 0
    assert import_data(client, payload)["activity_id"] == entry["activity_id"]


def test_climbs_reuse_existing_segments_and_compare(client, storage):
    ensure_defaults()
    first = import_data(client, sample_fit(length=320))["activity_id"]
    assert finish_job().state == "completed"
    second = import_data(client, sample_fit(length=400))["activity_id"]
    assert finish_job().state == "completed"
    before = client.get(f"/api/activities/{first}/metrics/").json()
    a = client.get(f"/api/activities/{first}/climbs/").json()[0]
    b = client.get(f"/api/activities/{second}/climbs/").json()[0]
    assert a["category"] == "minor"
    assert a["length_m"] >= 500 and a["grade_pct"] >= 3
    assert a["kcal"] == pytest.approx(before["metrics"]["kcal"])
    assert client.get("/api/climbs/").json()["count"] == 2
    assert a["id"] in [row["id"] for row in client.get("/api/climbs/?category=minor").json()["results"]]
    results = client.get("/api/climbs/compare/", {"id": [a["id"], b["id"]]}).json()
    assert [row["length_m"] for row in results] == [a["length_m"], b["length_m"]]
    assert client.get(f"/api/activities/{first}/metrics/").json() == before
    assert AnalysisVersion.objects.count() == 2


def test_browser_csrf_and_training_scenarios(storage):
    ensure_defaults()
    client = Client(enforce_csrf_checks=True)
    url = "/api/settings/"
    assert client.patch(url, {"map_tiles": False}, content_type="application/json").status_code == 403
    assert client.get("/api/csrf/").status_code == 200
    token = client.cookies["csrftoken"].value
    assert client.patch(url, {"map_tiles": True}, content_type="application/json", HTTP_X_CSRFTOKEN=token,
                        HTTP_ORIGIN="http://other.invalid").status_code == 403
    assert client.patch(url, {"map_tiles": False}, content_type="application/json", HTTP_X_CSRFTOKEN=token,
                        HTTP_ORIGIN="http://127.0.0.1:5173").status_code == 200
    data = client.post("/api/training/simulation/", {"days": 7, "scenarios": ["rest", "intense"]},
                       content_type="application/json", HTTP_X_CSRFTOKEN=token).json()
    assert data["scenarios"]["rest"][-1]["ctl"] == 0
    assert data["scenarios"]["intense"][-1]["atl"] > 0
    assert client.get("/api/training/dashboard/").status_code == 200


def test_initialize_is_idempotent(client, storage):
    ensure_defaults()
    ensure_defaults()
    assert client.get("/api/bicycles/").json()["count"] == 1
    assert len(client.get("/api/athletes/metrics/").json()) == 1


def test_period_comparison_uses_real_sessions(client, storage, fit_bytes):
    ensure_defaults()
    entry = import_data(client, fit_bytes)
    assert finish_job().state == "completed"
    activity = Activity.objects.get(pk=entry["activity_id"])
    stamp = timezone.localdate(activity.started_at).isoformat()
    comparison = client.get("/api/activities/compare-periods/", {
        "a_start": stamp, "a_end": stamp, "b_start": "2026-01-01", "b_end": "2026-01-01",
    }).json()
    assert comparison[0]["sessions"] == 1
    assert comparison[0]["estimated_5"] is not None
    assert comparison[1]["sessions"] == 0
    assert comparison[1]["work_kj"] is None


def test_calendar_and_recovery_inputs(client, storage):
    ensure_defaults()
    today = timezone.localdate()
    last = today + timedelta(days=3)
    day = today.isoformat()
    response = client.post("/api/training/recovery/", {"day": day, "illness": True}, content_type="application/json")
    assert response.status_code == 201
    assert client.get("/api/training/recommendations/").json()["title"] == "Descanso"
    payload = {"day": last.isoformat(), "title": "Rodaje", "kind": "workout", "duration_s": 3600, "intensity": 0.75}
    plan = client.post("/api/training/calendar/", payload, content_type="application/json").json()
    assert plan["load"] == pytest.approx(56.25)
    assert client.post("/api/training/calendar/", {"day": day, "title": "Descanso", "kind": "rest"},
                       content_type="application/json").status_code == 201
    shown = client.get("/api/training/calendar/", {"start": day, "end": last.isoformat()}).json()
    assert shown["daily"][-1]["status"] == "rest"
    assert shown["projected"][-1]["load"] == pytest.approx(56.25)



def test_worker_recovers_an_interrupted_job(client, storage, fit_bytes):
    ensure_defaults()
    import_data(client, fit_bytes)
    job = claim_job()
    assert job.state == "running"
    call_command("process_jobs", "--once")
    job.refresh_from_db()
    assert job.state == "completed", job.error

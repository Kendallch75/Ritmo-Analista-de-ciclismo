import hashlib
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from cycling.models import Activity, AnalysisVersion
from cycling.services import claim_job, ensure_defaults, process_job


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


def test_failed_fit_preserved_and_can_retry(client, storage):
    ensure_defaults()
    payload = b"malformed-fitness-file"
    entry = import_data(client, payload)
    job = finish_job()
    assert job.state == "failed"
    assert job.error.startswith("El archivo FIT")
    assert AnalysisVersion.objects.count() == 0
    assert import_data(client, payload)["activity_id"] == entry["activity_id"]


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

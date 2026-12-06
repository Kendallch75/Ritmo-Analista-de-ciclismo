import hashlib
import logging
import os
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

import numpy as np
from django.conf import settings
from django.db import transaction
from django.utils import timezone as local_time

from engine.analysis import VERSION, analyze, parameters, recorded_zone_times, training_intensity
from engine.fit import read_fit
from engine.geography import Geometry
from engine.performance import HR_ZONES, POWER_ZONES, zone_boundaries
from engine.physics import Parameters
from engine.training import DEFAULT_TSB, RULES, daily_series, load_values

from .models import (Activity, ActivityFile, ActivityLap, AnalysisVersion, ApplicationSettings,
                     Athlete, AthleteMetricsHistory, Bicycle, BicycleConfiguration,
                     PlannedWorkout, ProcessingJob, RouteSegment)

LOGGER = logging.getLogger(__name__)
FILE_LIMIT = 64 * 1024 * 1024
ATHLETE_VALUES = ("body_kg", "efficiency", "ftp", "hr_max", "hr_rest", "hr_threshold")
DEFAULT_SETTINGS = {
    "load_method": "tss_estimated", "recommendation_rules": RULES, "ctl_days": 42, "atl_days": 7, "map_tiles": False,
    "geometry": {}, "power_zone_edges": list(POWER_ZONES), "hr_zone_mode": "max", "hr_zone_edges": list(HR_ZONES),
    "trimp_a": .64, "trimp_b": 1.92, "ftp_factor": .95, "tsb_thresholds": DEFAULT_TSB,
    "readiness_weights": {"sleep_hours": 2, "hrv": 2, "resting_hr": 2, "soreness": 1,
                          "fatigue": 2, "rpe": 1, "balance": 1, "recent_load": 1},
}


def storage_folder(name: str) -> Path:
    path = settings.STORAGE / name
    path.mkdir(parents=True, exist_ok=True)
    return path


@transaction.atomic
def ensure_defaults() -> None:
    athlete, _ = Athlete.objects.get_or_create(id=1)
    AthleteMetricsHistory.objects.get_or_create(athlete=athlete, effective_on=date(1900, 1, 1))
    bicycle, _ = Bicycle.objects.get_or_create(id=1, defaults={"name": "Bicicleta de ruta"})
    BicycleConfiguration.objects.get_or_create(id=1, defaults={"bicycle": bicycle})
    ApplicationSettings.objects.get_or_create(id=1)
    for folder in ("fit", "analysis", "backups"):
        storage_folder(folder)


def app_options() -> dict:
    row = ApplicationSettings.objects.filter(pk=1).values_list("values", flat=True).first()
    return {**DEFAULT_SETTINGS, **(row or {})}


def local_day(stamp: datetime) -> date:
    return local_time.localdate(stamp)


def athlete_snapshot(day: date) -> dict:
    row = AthleteMetricsHistory.objects.filter(athlete_id=1, effective_on__lte=day).first()
    snap = {attr: getattr(row, attr) for attr in ATHLETE_VALUES} if row else {"body_kg": 62, "efficiency": .22}
    current = app_options()
    return {**snap, "effective_on": row.effective_on.isoformat() if row else None,
            **{k: current[k] for k in ("power_zone_edges", "hr_zone_mode", "hr_zone_edges", "trimp_a", "trimp_b")}}


def raise_ftp_from_activity(day: date, metrics: dict) -> tuple[float, date] | None:
    measured = metrics.get("measured_curve", {}).get(1200)
    effort = measured or metrics.get("estimated_curve", {}).get(1200)
    if not effort:
        return None
    ftp = round(effort * app_options()["ftp_factor"], 1)
    today = local_time.localdate()
    current = AthleteMetricsHistory.objects.filter(athlete_id=1, effective_on__lte=today).first()
    if not 10 <= ftp <= 1500 or (current and current.ftp is not None and ftp <= current.ftp):
        return None

    # Date the estimate from the effort when it can apply without replacing a more recent entry.
    effective_on = min(day, today)
    if current and current.effective_on > effective_on:
        effective_on = today
    values = {attr: getattr(current, attr) for attr in ATHLETE_VALUES} if current else {}
    note = f"FTP automático · 20 min {'medidos' if measured else 'estimados'}"
    if current and current.effective_on == effective_on and current.note and not current.note.startswith("FTP automático"):
        note = current.note
    AthleteMetricsHistory.objects.update_or_create(athlete_id=1, effective_on=effective_on,
                                                  defaults={**values, "ftp": ftp, "note": note})
    return ftp, effective_on


def fit_path(sha: str) -> Path:
    return storage_folder("fit") / f"{sha}.fit"


def enqueue_file(upload, configuration: BicycleConfiguration) -> dict:
    if Path(upload.name).suffix.lower() != ".fit" or not 14 <= upload.size <= FILE_LIMIT:
        raise ValueError("Selecciona un archivo .FIT de hasta 64 MiB.")
    digest = hashlib.sha256()
    temporary = None
    try:
        with NamedTemporaryFile(dir=storage_folder("fit"), suffix=".part", delete=False) as staged:
            temporary = Path(staged.name)
            for chunk in upload.chunks():
                digest.update(chunk)
                staged.write(chunk)
        sha = digest.hexdigest()
        with transaction.atomic():
            source = ActivityFile.objects.filter(sha256=sha).first()
            if source:
                activity = source.activity
                job = activity.jobs.order_by("-id").first()
                return {"filename": upload.name, "activity_id": activity.pk, "job_id": job.pk if job else None,
                        "duplicate": True}
            destination = fit_path(sha)
            os.replace(temporary, destination)
            source = ActivityFile.objects.create(sha256=sha, filename=Path(upload.name).name[:255],
                                                 byte_size=upload.size)
            activity = Activity.objects.create(source=source, title=Path(upload.name).stem[:180],
                                               configuration=configuration)
            job = ProcessingJob.objects.create(activity=activity)
            return {"filename": upload.name, "activity_id": activity.pk, "job_id": job.pk, "duplicate": False}
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


@transaction.atomic
def claim_job() -> ProcessingJob | None:
    job = ProcessingJob.objects.filter(state="pending").order_by("id").first()
    if job:
        job.state, job.progress = "running", 10
        job.save(update_fields=["state", "progress", "updated_at"])
    return job


def process_job(job: ProcessingJob) -> None:
    activity = Activity.objects.select_related("source", "configuration", "latest").get(pk=job.activity_id)
    written = None
    try:
        recording = read_fit(fit_path(activity.source.sha256))
        started = datetime.fromtimestamp(min(row["timestamp"] for row in recording.records), timezone.utc)
        day = local_day(started)
        historic = activity.latest.snapshot if activity.latest_id else None
        athlete = (historic["athlete"] if historic and not job.options.get("refresh_athlete")
                   else athlete_snapshot(day))
        config_id = job.options.get("configuration_id", activity.configuration_id)
        configuration = BicycleConfiguration.objects.get(pk=config_id)
        physical = dict(historic["physical"]) if historic else {}
        physical.update(body_kg=athlete["body_kg"], efficiency=athlete["efficiency"])
        if not historic or "configuration_id" in job.options:
            physical.update(
                equipment_kg=configuration.bicycle_kg + configuration.extra_kg,
                **{key: getattr(configuration, key) for key in ("cda", "crr", "drivetrain", "inertia_kg")},
            )
        p = Parameters(**{**physical, **job.options.get("physical", {})})
        geometry = Geometry(**{**(historic["geometry"] if historic else app_options()["geometry"]),
                               **job.options.get("geometry", {})})
        job.progress = 40
        job.save(update_fields=["progress", "updated_at"])
        metrics, quality, spatial, segments, data = analyze(recording, p, geometry, athlete)
        job.progress = 80
        job.save(update_fields=["progress", "updated_at"])
        key = uuid4().hex
        archive = storage_folder("analysis") / f"{key}.npz"
        with NamedTemporaryFile(dir=archive.parent, suffix=".part", delete=False) as staged:
            temporary = Path(staged.name)
        try:
            arrays = {f"spatial_{k}": np.asarray(v, dtype=float) for k, v in spatial.items()}
            with temporary.open("wb") as output:
                np.savez_compressed(output, **data, **arrays)
            os.replace(temporary, archive)
        finally:
            temporary.unlink(missing_ok=True)
        written = archive
        with transaction.atomic():
            raised = raise_ftp_from_activity(day, metrics) if not activity.latest_id else None
            if raised and raised[1] <= day and raised[0] > (athlete.get("ftp") or 0):
                ftp, effective_on = raised
                athlete = {**athlete, "ftp": ftp, "effective_on": effective_on.isoformat()}
                metrics.update(training_intensity(metrics["np_w"], metrics["measured_s"] + metrics["estimated_s"], athlete))
                metrics.update(recorded_zone_times(data, zone_boundaries(athlete)))
            snapshot = {**parameters(p, geometry, athlete), "configuration_id": configuration.pk,
                        "sessions": recording.sessions, "events": recording.events}
            version = AnalysisVersion.objects.create(activity=activity, engine=VERSION, snapshot=snapshot,
                                                      metrics=metrics, quality=quality, storage_key=key)
            RouteSegment.objects.bulk_create([
                RouteSegment(analysis=version, number=s["number"], type=s["type"],
                             start_m=s["start_m"], end_m=s["end_m"], metrics=s) for s in segments])
            if not activity.latest_id:
                ActivityLap.objects.bulk_create([ActivityLap(activity=activity, number=i, data=lap)
                                                 for i, lap in enumerate(recording.laps, 1)])
            Activity.objects.filter(pk=activity.pk).update(started_at=started, latest=version,
                                                           configuration=configuration)
            job.progress, job.state, job.error = 100, "completed", ""
            job.save(update_fields=["progress", "state", "error", "updated_at"])
        written = None
    except Exception as error:
        if written:
            written.unlink(missing_ok=True)
        if not isinstance(error, ValueError):
            LOGGER.exception("No se pudo procesar el trabajo FIT %s", job.id)
        job.state = "failed"
        job.error = str(error) if isinstance(error, ValueError) else "El análisis falló. Revisa el registro local del proceso."
        job.save(update_fields=["state", "error", "updated_at"])


def read_arrays(version: AnalysisVersion, keys: list[str] | None = None) -> dict:
    path = storage_folder("analysis") / f"{version.storage_key}.npz"
    with np.load(path, allow_pickle=False) as source:
        return {key: source[key] for key in (keys or source.files)}


def display_indexes(data: np.ndarray, cap: int, offset: int = 0) -> np.ndarray:
    if len(data) <= cap:
        return np.arange(len(data)) + offset
    bounds = np.linspace(1, len(data) - 1, max(2, cap // 2), dtype=int)
    selected = [0, len(data) - 1]
    for l, r in zip(bounds[:-1], bounds[1:]):
        values = data[l:r]
        finite = np.flatnonzero(np.isfinite(values))
        if len(finite):
            selected.extend([l + finite[np.argmin(values[finite])], l + finite[np.argmax(values[finite])]])
        else:
            selected.append(l)
    return np.asarray(sorted(set(selected))) + offset


def friendly_array(values: np.ndarray) -> list:
    return np.where(np.isfinite(values), values, None).tolist()


def training_table(method: str, through: date, since: date | None = None) -> tuple[list, list]:
    activities = Activity.objects.filter(latest__isnull=False).select_related("latest").order_by("started_at")
    daily: dict[date, float | None] = {}
    activity_data = []
    for activity in activities:
        day = local_day(activity.started_at)
        if day > through:
            continue
        metrics = activity.latest.metrics
        load = load_values(metrics, activity.rpe)[method]
        if load is None or (day in daily and daily[day] is None):
            daily[day] = None
        else:
            daily[day] = daily.get(day, 0) + load
        activity_data.append({"id": activity.pk, "title": activity.title, "date": day.isoformat(),
                              "rpe": activity.rpe, "load": load, "started_at": activity.started_at, **metrics})
    markers = list(PlannedWorkout.objects.filter(day__lte=through, kind__in=["rest", "missing"]))
    rest = {item.day for item in markers if item.kind == "rest"}
    for day in {item.day for item in markers if item.kind == "missing"}:
        if day not in daily:
            daily[day] = None
            rest.discard(day)
    start = min([*(daily.keys()), *rest, since or through])
    current = app_options()
    return (daily_series(start, through, daily, rest, current["ctl_days"], current["atl_days"]),
            activity_data)

from datetime import date

from django.db import models
from django.db.models import Q


class Athlete(models.Model):
    name = models.CharField(max_length=100, default="Ciclista")
    age = models.PositiveSmallIntegerField(null=True, blank=True)
    height_cm = models.FloatField(null=True, blank=True)
    experience = models.CharField(max_length=80, blank=True)
    goals = models.TextField(blank=True)
    weekly_hours = models.FloatField(null=True, blank=True)


class AthleteMetricsHistory(models.Model):
    athlete = models.ForeignKey(Athlete, related_name="history", on_delete=models.CASCADE)
    effective_on = models.DateField(default=date(1900, 1, 1))
    body_kg = models.FloatField(default=62)
    efficiency = models.FloatField(default=.22)
    ftp = models.FloatField(null=True, blank=True)
    hr_max = models.PositiveSmallIntegerField(null=True, blank=True)
    hr_rest = models.PositiveSmallIntegerField(null=True, blank=True)
    hr_threshold = models.PositiveSmallIntegerField(null=True, blank=True)
    note = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["-effective_on"]
        constraints = [models.UniqueConstraint(fields=["athlete", "effective_on"],
                                                name="one_metric_snapshot_per_day")]


class Bicycle(models.Model):
    name = models.CharField(max_length=100)
    bicycle_type = models.CharField(max_length=80, default="Ruta")


class BicycleConfiguration(models.Model):
    bicycle = models.ForeignKey(Bicycle, related_name="configurations", on_delete=models.CASCADE)
    name = models.CharField(max_length=100, default="Habitual")
    bicycle_kg = models.FloatField(default=9)
    extra_kg = models.FloatField(default=1)
    tires = models.CharField(max_length=80, blank=True)
    surface = models.CharField(max_length=80, default="Asfalto normal")
    position = models.CharField(max_length=80, default="Habitual")
    cda = models.FloatField(default=.32)
    crr = models.FloatField(default=.004)
    drivetrain = models.FloatField(default=.97)
    inertia_kg = models.FloatField(default=0)


class ActivityFile(models.Model):
    sha256 = models.CharField(max_length=64, unique=True)
    filename = models.CharField(max_length=255)
    byte_size = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class Activity(models.Model):
    source = models.OneToOneField(ActivityFile, on_delete=models.PROTECT, related_name="activity")
    title = models.CharField(max_length=180)
    started_at = models.DateTimeField(db_index=True, null=True)
    configuration = models.ForeignKey(BicycleConfiguration, on_delete=models.PROTECT)
    rpe = models.FloatField(null=True, blank=True)
    latest = models.ForeignKey("AnalysisVersion", related_name="+", null=True,
                               on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-started_at", "-id"]


class ActivityLap(models.Model):
    activity = models.ForeignKey(Activity, on_delete=models.CASCADE, related_name="laps")
    number = models.PositiveIntegerField()
    data = models.JSONField()


class AnalysisVersion(models.Model):
    activity = models.ForeignKey(Activity, on_delete=models.CASCADE, related_name="versions")
    engine = models.CharField(max_length=30)
    snapshot = models.JSONField()
    metrics = models.JSONField()
    quality = models.JSONField()
    storage_key = models.CharField(max_length=48, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)


class RouteSegment(models.Model):
    analysis = models.ForeignKey(AnalysisVersion, on_delete=models.CASCADE, related_name="segments")
    number = models.PositiveIntegerField()
    type = models.CharField(max_length=12, db_index=True)
    start_m = models.FloatField()
    end_m = models.FloatField()
    metrics = models.JSONField()

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["analysis", "number"], name="unique_segment_number")]


class ProcessingJob(models.Model):
    activity = models.ForeignKey(Activity, on_delete=models.CASCADE, related_name="jobs")
    state = models.CharField(max_length=12, default="pending", db_index=True)
    progress = models.PositiveSmallIntegerField(default=0)
    options = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["activity"], name="one_active_analysis_job",
                                                condition=Q(state__in=["pending", "running"]))]


class ApplicationSettings(models.Model):
    values = models.JSONField(default=dict)


class RecoveryRecord(models.Model):
    day = models.DateField(unique=True)
    sleep_hours = models.FloatField(null=True, blank=True)
    hrv = models.FloatField(null=True, blank=True)
    resting_hr = models.PositiveSmallIntegerField(null=True, blank=True)
    fatigue = models.FloatField(null=True, blank=True)
    soreness = models.FloatField(null=True, blank=True)
    illness = models.BooleanField(default=False)
    pain = models.BooleanField(default=False)
    symptoms = models.BooleanField(default=False)
    notes = models.TextField(blank=True)


class PlannedWorkout(models.Model):
    day = models.DateField(db_index=True)
    title = models.CharField(max_length=160)
    kind = models.CharField(max_length=16, choices=[
        ("workout", "Entrenamiento"), ("rest", "Descanso"), ("missing", "Sin información")])
    duration_s = models.PositiveIntegerField(null=True, blank=True)
    np_w = models.FloatField(null=True, blank=True)
    intensity = models.FloatField(null=True, blank=True)
    load = models.FloatField(null=True, blank=True)


class PowerCalibration(models.Model):
    configuration = models.ForeignKey(BicycleConfiguration, null=True, on_delete=models.SET_NULL)
    calibration_ids = models.JSONField()
    validation_ids = models.JSONField()
    result = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

import math

from rest_framework import serializers

from engine.performance import POWER_ZONES, zone_boundaries
from engine.physics import MAX_DRAFTING_REDUCTION
from engine.training import METHODS, QUALITY_SESSIONS

from .models import (Activity, AnalysisVersion, Athlete, AthleteMetricsHistory, Bicycle,
                     BicycleConfiguration, PlannedWorkout, ProcessingJob, RecoveryRecord)


class FiniteFloatField(serializers.FloatField):
    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        if not math.isfinite(value):
            raise serializers.ValidationError("Introduce un n\u00famero finito.")
        return value


def numeric(minimum, maximum, **kwargs):
    return FiniteFloatField(min_value=minimum, max_value=maximum, **kwargs)


class AthleteSerializer(serializers.ModelSerializer):
    age = serializers.IntegerField(min_value=5, max_value=120, required=False, allow_null=True)
    height_cm = numeric(80, 250, required=False, allow_null=True)
    weekly_hours = numeric(0, 168, required=False, allow_null=True)

    class Meta:
        model = Athlete
        fields = "__all__"


class HistorySerializer(serializers.ModelSerializer):
    body_kg = numeric(15, 300)
    ftp = numeric(10, 1500, required=False, allow_null=True)
    efficiency = numeric(.1, .4)
    hr_max = serializers.IntegerField(min_value=50, max_value=250, required=False, allow_null=True)
    hr_rest = serializers.IntegerField(min_value=25, max_value=150, required=False, allow_null=True)
    hr_threshold = serializers.IntegerField(min_value=30, max_value=250, required=False, allow_null=True)

    def validate(self, attrs):
        rest, maximum, threshold = (attrs.get(name) for name in ("hr_rest", "hr_max", "hr_threshold"))
        if rest and maximum and rest >= maximum or threshold and rest and threshold <= rest or (
                threshold and maximum and threshold > maximum):
            raise serializers.ValidationError("Revisa el orden de las frecuencias cardíacas.")
        return attrs

    class Meta:
        model = AthleteMetricsHistory
        exclude = ("athlete",)
        validators = []


class BicycleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Bicycle
        fields = "__all__"


class ConfigurationSerializer(serializers.ModelSerializer):
    bicycle_name = serializers.CharField(source="bicycle.name", read_only=True)
    bicycle_kg = numeric(2, 80, required=False)
    extra_kg = numeric(0, 100, required=False)
    cda = numeric(.05, 1.5, required=False)
    crr = numeric(.001, .08, required=False)
    drivetrain = numeric(.5, 1, required=False)
    inertia_kg = numeric(0, 15, required=False)

    class Meta:
        model = BicycleConfiguration
        fields = "__all__"


class GeometrySerializer(serializers.Serializer):
    step_m = numeric(2, 50, required=False)
    before_m = numeric(10, 500, required=False)
    after_m = numeric(10, 500, required=False)
    change_pp = numeric(.2, 25, required=False)
    flat_pct = numeric(.5, 15, required=False)
    persistence_m = numeric(10, 500, required=False)
    min_segment_m = numeric(20, 1500, required=False)
    max_interpolation_m = numeric(10, 1000, required=False)
    hysteresis_pp = numeric(0, 3, required=False)


class PhysicsSerializer(serializers.Serializer):
    body_kg = numeric(15, 300, required=False)
    efficiency = numeric(.1, .4, required=False)
    equipment_kg = numeric(2, 140, required=False)
    cda = numeric(.05, 1.5, required=False)
    crr = numeric(.001, .08, required=False)
    drivetrain = numeric(.5, 1, required=False)
    inertia_kg = numeric(0, 15, required=False)
    headwind_mps = numeric(-35, 35, required=False, allow_null=True)
    ambient_c = numeric(-40, 60, required=False, allow_null=True)
    pressure_pa = numeric(30_000, 115_000, required=False, allow_null=True)
    gravity = numeric(9.7, 9.9, required=False)
    context = serializers.ChoiceField(["solo", "group", "drafting", "aero"], required=False)
    drafting_reduction = numeric(0, MAX_DRAFTING_REDUCTION, required=False)
    energy_model = serializers.ChoiceField(["gross", "incremental"], required=False)
    resting_w = numeric(20, 250, required=False)
    coasting_w = numeric(0, 150, required=False)
    incremental_efficiency = numeric(.1, .5, required=False)


class ReanalysisSerializer(serializers.Serializer):
    configuration_id = serializers.PrimaryKeyRelatedField(queryset=BicycleConfiguration.objects.all(),
                                                          required=False)
    refresh_athlete = serializers.BooleanField(required=False)
    physical = PhysicsSerializer(required=False)
    geometry = GeometrySerializer(required=False)


class ActivitySerializer(serializers.ModelSerializer):
    filename = serializers.CharField(source="source.filename", read_only=True)
    analysis_id = serializers.IntegerField(source="latest_id", allow_null=True, read_only=True)
    metrics = serializers.SerializerMethodField()
    rpe = numeric(0, 10, required=False, allow_null=True)
    job = serializers.SerializerMethodField()

    def get_metrics(self, obj):
        return obj.latest.metrics if obj.latest_id else None

    def get_job(self, obj):
        jobs = obj.jobs.all()
        job = jobs[0] if len(jobs) else None
        return JobSerializer(job).data if job else None

    class Meta:
        model = Activity
        fields = ("id", "title", "started_at", "configuration", "rpe", "filename", "analysis_id", "metrics", "job")
        read_only_fields = ("started_at", "configuration")


class VersionSerializer(serializers.ModelSerializer):
    zone_edges = serializers.SerializerMethodField()

    def get_zone_edges(self, obj):
        return zone_boundaries(obj.snapshot["athlete"])

    class Meta:
        model = AnalysisVersion
        exclude = ("storage_key",)


class JobSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProcessingJob
        fields = ("id", "activity_id", "state", "progress", "error", "created_at", "updated_at")


class RecoverySerializer(serializers.ModelSerializer):
    sleep_hours = numeric(0, 24, required=False, allow_null=True)
    hrv = numeric(1, 300, required=False, allow_null=True)
    resting_hr = serializers.IntegerField(min_value=25, max_value=200, required=False, allow_null=True)
    fatigue = numeric(0, 10, required=False, allow_null=True)
    soreness = numeric(0, 10, required=False, allow_null=True)

    class Meta:
        model = RecoveryRecord
        fields = "__all__"
        validators = []


class PlanSerializer(serializers.ModelSerializer):
    duration_s = serializers.IntegerField(min_value=0, max_value=86400, allow_null=True, required=False)
    np_w = numeric(0, 1500, required=False, allow_null=True)
    intensity = numeric(0, 3, required=False, allow_null=True)
    load = numeric(0, 2000, required=False, allow_null=True)

    def validate(self, attrs):
        if attrs.get("kind") == "workout":
            from .services import athlete_snapshot
            ftp = athlete_snapshot(attrs["day"]).get("ftp")
            if attrs.get("intensity") is None and attrs.get("np_w") is not None and ftp:
                attrs["intensity"] = attrs["np_w"] / ftp
            if attrs.get("load") is None and attrs.get("duration_s") is not None and attrs.get("intensity") is not None:
                attrs["load"] = 100 * attrs["duration_s"] / 3600 * attrs["intensity"] ** 2
        else:
            attrs.update(duration_s=None, np_w=None, intensity=None,
                         load=0 if attrs.get("kind") == "rest" else None)
        return attrs

    class Meta:
        model = PlannedWorkout
        fields = "__all__"


class RecommendationSerializer(serializers.Serializer):
    short_sleep_hours = numeric(2, 10, required=False)
    high_fatigue = numeric(4, 10, required=False)
    hard_if = numeric(.65, 1.3, required=False)
    hard_sessions = serializers.IntegerField(min_value=1, max_value=12, required=False)
    streak_days = serializers.IntegerField(min_value=2, max_value=14, required=False)
    known_days = serializers.IntegerField(min_value=3, max_value=7, required=False)
    readiness_min = numeric(40, 95, required=False)
    quality_focus = serializers.ChoiceField(list(QUALITY_SESSIONS), required=False)


class SettingsSerializer(serializers.Serializer):
    load_method = serializers.ChoiceField(METHODS, required=False)
    ctl_days = numeric(2, 180, required=False)
    atl_days = numeric(2, 90, required=False)
    map_tiles = serializers.BooleanField(required=False)
    recommendation_rules = RecommendationSerializer(required=False)
    geometry = GeometrySerializer(required=False)
    power_zone_edges = serializers.ListField(child=numeric(.1, 3), min_length=len(POWER_ZONES),
                                             max_length=len(POWER_ZONES), required=False)
    hr_zone_mode = serializers.ChoiceField(["max", "reserve", "threshold"], required=False)
    hr_zone_edges = serializers.ListField(child=numeric(.1, 2), min_length=2, max_length=9, required=False)
    trimp_a = numeric(.01, 10, required=False)
    trimp_b = numeric(0, 8, required=False)
    ftp_factor = numeric(.65, 1.15, required=False)
    tsb_thresholds = serializers.ListField(child=numeric(-200, 200), min_length=5,
                                          max_length=5, required=False)
    readiness_weights = serializers.DictField(child=numeric(0, 10), required=False)

    def validate(self, attrs):
        for key in ("power_zone_edges", "hr_zone_edges", "tsb_thresholds"):
            values = attrs.get(key, [])
            if values != sorted(set(values)):
                raise serializers.ValidationError({key: "Usa umbrales distintos en orden ascendente."})
        if "readiness_weights" in attrs:
            from .services import DEFAULT_SETTINGS
            weights = attrs["readiness_weights"]
            if set(weights) - set(DEFAULT_SETTINGS["readiness_weights"]) or not sum(weights.values()):
                raise serializers.ValidationError({"readiness_weights": "Revisa los nombres y valores de los pesos."})
        return attrs


class SimulationSerializer(serializers.Serializer):
    start = serializers.DateField(required=False)
    days = serializers.ChoiceField([3, 7, 14, 30, 42], default=14)
    workouts = PlanSerializer(many=True, max_length=42, required=False)
    scenarios = serializers.ListField(child=serializers.ChoiceField(
        ["rest", "recovery", "endurance", "intense", "deload", "race", "custom"]), min_length=1, max_length=7,
        required=False)


def read_float(query, key, default=None):
    if key not in query:
        return default
    try:
        value = float(query[key])
        if not math.isfinite(value):
            raise ValueError
        return value
    except (TypeError, ValueError) as error:
        raise serializers.ValidationError({key: "Introduce un número finito."}) from error

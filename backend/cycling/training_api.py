from collections import defaultdict
from datetime import date, timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from engine.analysis import recorded_zone_times
from engine.calibration import calibrate, design
from engine.fit import read_fit
from engine.load_calibration import fit_load_conversion
from engine.performance import critical_power, curve_ftp_proxy, zone_boundaries
from engine.physics import Parameters
from engine.training import METHODS, daily_series, load_values, monotony, recommendation, recovery_score

from .models import Activity, AthleteMetricsHistory, PlannedWorkout, PowerCalibration, RecoveryRecord, RouteSegment
from .serializers import PlanSerializer, RecoverySerializer, SimulationSerializer
from .services import app_options, athlete_snapshot, fit_path, read_arrays, training_table


def parse_day(value, fallback=None):
    if not value and fallback is not None:
        return fallback
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError) as error:
        raise serializers.ValidationError("Usa una fecha válida con formato AAAA-MM-DD.") from error


def method_for(request):
    method = request.query_params.get("method", app_options()["load_method"])
    if method not in METHODS:
        raise serializers.ValidationError("Selecciona un método de carga válido.")
    return method


def weekly_zone_times(activities: list[dict], boundaries: dict) -> dict:
    totals = {f"{name}_zones_s": [0.0] * (len(edges) + 1) if edges else None
              for name, edges in boundaries.items()}
    if not any(totals.values()):
        return totals
    for activity in Activity.objects.filter(pk__in=[item["id"] for item in activities]).select_related("latest"):
        version = activity.latest
        if zone_boundaries(version.snapshot["athlete"]) == boundaries:
            metrics = version.metrics
        else:
            data = read_arrays(version, ["t", "valid", "paused", "power", "hr_i"])
            metrics = recorded_zone_times(data, boundaries)
        for key, durations in totals.items():
            if durations and metrics.get(key):
                totals[key] = [before + new for before, new in zip(durations, metrics[key], strict=True)]
    return totals


@api_view(["GET"])
def training(request, section):
    today = timezone.localdate()
    method = method_for(request)
    options = app_options()
    series, activities = training_table(method, today, today - timedelta(days=89))
    active = [a for a in activities if a["date"] >= (today - timedelta(days=13)).isoformat()]
    last_three = [a for a in active if a["date"] >= (today - timedelta(days=2)).isoformat()]
    wellness = list(RecoveryRecord.objects.filter(day__range=(today - timedelta(days=35), today))
                    .order_by("-day").values())
    record = next((r for r in wellness if r["day"] == today), {})
    baseline = [r for r in wellness if r["day"] != today]
    readiness = recovery_score(record, baseline, last_three[-1] if last_three else {}, series[-1],
                               options["readiness_weights"])
    start_24h = timezone.now() - timedelta(hours=24)
    recent_24h = [a for a in active if a["started_at"] + timedelta(seconds=a["duration_s"]) >= start_24h]
    load_24h = sum(a["load"] for a in recent_24h) if recent_24h and all(a["load"] is not None for a in recent_24h) else None
    advice = recommendation(series, active, record, baseline, method, options["tsb_thresholds"], load_24h,
                            options["recommendation_rules"], readiness)
    if section == "readiness":
        return Response(readiness)
    if section == "recommendations":
        return Response(advice)
    if section == "load":
        return Response({"method": method, "daily": series[-3650:]})
    if section in {"fitness", "fatigue", "form"}:
        field = {"fitness": "ctl", "fatigue": "atl", "form": "tsb"}[section]
        return Response({"method": method, "daily": [{"date": r["date"], field: r[field],
                                                       "status": r["status"]} for r in series[-3650:]]})
    start = today - timedelta(days=today.weekday())
    weekly = [a for a in activities if a["date"] >= start.isoformat()]
    weekly_daily = [r for r in series if r["date"] >= start.isoformat()]
    by_week = defaultdict(lambda: {"distance_m": 0, "moving_s": 0, "load": 0,
                                   "ascent_m": 0, "work_kj": 0, "kcal": 0})
    by_month = defaultdict(lambda: {"load": 0, "known_days": 0})
    for r in series[-365:]:
        stamp = date.fromisoformat(r["date"])
        group = by_week[(stamp - timedelta(days=stamp.weekday())).isoformat()]
        if r["load"] is not None:
            group["load"] += r["load"]
            by_month[r["date"][:7]]["load"] += r["load"]
            by_month[r["date"][:7]]["known_days"] += 1
    for a in activities:
        stamp = date.fromisoformat(a["date"])
        if stamp < today - timedelta(days=365):
            continue
        group = by_week[(stamp - timedelta(days=stamp.weekday())).isoformat()]
        for key in ("distance_m", "moving_s", "ascent_m", "work_kj", "kcal"):
            group[key] += a.get(key) or 0
    week = dict(by_week[start.isoformat()])
    week["load"] = sum(r["load"] for r in weekly_daily if r["load"] is not None) if (
        any(r["load"] is not None for r in weekly_daily)) else None
    week["sessions"] = len(weekly)
    week["rest"] = sum(r["status"] == "rest" for r in weekly_daily)
    week["hard"] = sum((a.get("if") or 0) >= .9 or (a.get("rpe") or 0) >= 7 for a in weekly)
    profile = athlete_snapshot(today)
    boundaries = zone_boundaries(profile)
    week.update(weekly_zone_times(weekly, boundaries))
    week.update(monotony([r["load"] for r in weekly_daily] if len(weekly_daily) == 7 else []))
    return Response({"today": today, "method": method, "profile": profile, "zone_edges": boundaries,
                     "latest": series[-1], "series": series[-180:], "readiness": readiness,
                     "recommendation": advice, "week": week,
                     "weeks": [{"date": k, **v} for k, v in sorted(by_week.items())],
                     "months": [{"date": k, **v} for k, v in sorted(by_month.items())],
                     "recent": [{k: a[k] for k in ("id", "title", "date", "distance_m",
                                                  "moving_s", "ascent_m", "power_mean_w", "power_source")}
                                for a in reversed(activities[-5:])] })


@api_view(["GET", "POST"])
def recovery(request):
    if request.method == "GET":
        return Response(RecoverySerializer(RecoveryRecord.objects.order_by("-day")[:90], many=True).data)
    form = RecoverySerializer(data=request.data)
    form.is_valid(raise_exception=True)
    values = dict(form.validated_data)
    day = values.pop("day")
    row, created = RecoveryRecord.objects.update_or_create(day=day, defaults=values)
    return Response(RecoverySerializer(row).data, status=201 if created else 200)


@api_view(["GET", "POST"])
def calendar(request):
    if request.method == "POST":
        form = PlanSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        with transaction.atomic():
            if form.validated_data["kind"] != "workout":
                day = form.validated_data["day"]
                row = PlannedWorkout.objects.filter(day=day, kind__in=["rest", "missing"]).first()
                if row:
                    form.instance = row
            item = form.save()
        return Response(PlanSerializer(item).data, status=201)
    today = timezone.localdate()
    first = parse_day(request.query_params.get("start"), today.replace(day=1))
    last = parse_day(request.query_params.get("end"), first + timedelta(days=41))
    if not 0 <= (last - first).days <= 93:
        raise serializers.ValidationError("El calendario admite períodos de hasta 94 días.")
    method = method_for(request)
    history, actual = training_table(method, min(today, last), min(first, today))
    planned = PlannedWorkout.objects.filter(day__range=(first, last)).order_by("day", "id")
    projection = []
    if last > today and method.startswith("tss"):
        amounts = defaultdict(float)
        known_rest = set()
        for item in planned:
            if item.day <= today:
                continue
            if item.kind == "rest":
                known_rest.add(item.day)
            elif item.kind == "workout" and item.load is not None:
                amounts[item.day] += item.load
        options = app_options()
        initial = (history[-1]["ctl"] or 0, history[-1]["atl"] or 0) if history else (0, 0)
        projection = daily_series(today + timedelta(days=1), last, amounts, known_rest,
                                  options["ctl_days"], options["atl_days"], initial)
    return Response({"planned": PlanSerializer(planned, many=True).data, "method": method,
                     "daily": [r for r in history if r["date"] >= first.isoformat()],
                     "projected": [r for r in projection if r["date"] >= first.isoformat()],
                     "actual": [{k: a[k] for k in ("id", "title", "date", "duration_s",
                                                  "distance_m", "load", "if")} for a in actual
                                if a["date"] >= first.isoformat()]})


class PlanDetail(generics.DestroyAPIView):
    queryset = PlannedWorkout.objects.all()


@api_view(["POST"])
def simulation(request):
    form = SimulationSerializer(data=request.data)
    form.is_valid(raise_exception=True)
    values = form.validated_data
    today = timezone.localdate()
    start = values.get("start", today)
    if start < today or (start - today).days > 730:
        raise serializers.ValidationError("Selecciona una fecha entre hoy y los siguientes dos años.")
    length = int(values["days"])
    dates = [start + timedelta(days=i) for i in range(length)]
    options = app_options()
    method = method_for(request)
    if not method.startswith("tss"):
        raise serializers.ValidationError("La simulación de TSS requiere seleccionar una serie TSS.")
    history, _ = training_table(method, min(today, start - timedelta(days=1)))
    previous = history[-1]
    initial = (previous["ctl"] or 0, previous["atl"] or 0)
    scenario_loads = {
        "rest": [0], "recovery": [18, 0], "endurance": [52, 0, 38, 0, 45, 60, 0],
        "intense": [85, 0, 35, 0, 95, 25, 0], "deload": [28, 0, 20, 0, 30, 35, 0],
        "race": [35, 0, 25, 0, 15, 0, 105],
    }
    custom = defaultdict(float)
    for item in values.get("workouts", []):
        if not start <= item["day"] <= dates[-1]:
            raise serializers.ValidationError("La fecha de cada sesión debe quedar dentro del horizonte simulado.")
        if item.get("load") is not None:
            custom[item["day"]] += item["load"]
        elif item["kind"] == "workout":
            raise serializers.ValidationError("Define una carga o una duración con IF (o NP y FTP disponible).")
    result = {}
    for scenario in values.get("scenarios", [*scenario_loads, "custom"]):
        pattern = scenario_loads.get(scenario, [0])
        amounts = dict(custom) if scenario == "custom" else {d: pattern[i % len(pattern)]
                                                            for i, d in enumerate(dates)}
        if scenario == "race":
            amounts = {d: [35, 0, 25, 0, 15, 0, 105][i - max(0, length - 7)]
                       if i >= max(0, length - 7) and d != dates[-1] else 105 if d == dates[-1] else 40
                       for i, d in enumerate(dates)}
        result[scenario] = daily_series(start, dates[-1], amounts, set(dates) - amounts.keys(),
                                        options["ctl_days"], options["atl_days"], initial)
    return Response({"assumed_initial": previous["ctl"] is None, "method": method, "scenarios": result})


@api_view(["GET"])
def performance(request, section):
    today = timezone.localdate()
    snapshot = athlete_snapshot(today)
    options = app_options()
    start = parse_day(request.query_params.get("start"), date(1900, 1, 1))
    end = parse_day(request.query_params.get("end"), today)
    if start > end:
        raise serializers.ValidationError("La fecha inicial debe preceder a la final.")
    reports = Activity.objects.filter(latest__isnull=False, started_at__date__range=(start, end)).select_related("latest")
    measured, estimated = {}, {}
    for ride in reports:
        for label, curve in (("measured", measured), ("estimated", estimated)):
            for secs, watts in ride.latest.metrics.get(f"{label}_curve", {}).items():
                if secs not in curve or watts > curve[secs]["watts"]:
                    curve[secs] = {"watts": watts, "activity_id": ride.pk}
    ftp_est = measured.get("1200") or estimated.get("1200")
    modeled_ftp = curve_ftp_proxy({int(k): v["watts"] for k, v in measured.items()})
    modeled_source = "measured" if modeled_ftp is not None else None
    if modeled_ftp is None:
        modeled_ftp = curve_ftp_proxy({int(k): v["watts"] for k, v in estimated.items()})
        modeled_source = "estimated" if modeled_ftp is not None else None
    history = list(AthleteMetricsHistory.objects.filter(athlete_id=1).values(
        "effective_on", "body_kg", "ftp", "hr_threshold", "note"))
    result = {"measured": measured, "estimated": estimated, "ftp": snapshot.get("ftp"), "history": history,
              "ftp_20min_w": ftp_est["watts"] * options["ftp_factor"] if ftp_est else None,
              "ftp_20min_source": "measured" if "1200" in measured else "estimated" if ftp_est else None,
              "ftp_factor": options["ftp_factor"], "ftp_curve_w": modeled_ftp, "ftp_curve_source": modeled_source}
    return Response(result)


@api_view(["GET"])
def load_conversion(request):
    source = request.query_params.get("source")
    target = request.query_params.get("target")
    if source not in METHODS or target not in METHODS or source == target:
        raise serializers.ValidationError("Selecciona dos m\u00e9todos de carga diferentes.")
    rides = Activity.objects.filter(latest__isnull=False).select_related("latest").order_by("started_at", "pk")
    pairs = []
    for ride in rides:
        loads = load_values(ride.latest.metrics, ride.rpe)
        if loads[source] is not None and loads[target] is not None:
            pairs.append((loads[source], loads[target]))
    try:
        return Response({"source": source, "target": target, **fit_load_conversion(pairs)})
    except ValueError as error:
        raise serializers.ValidationError(str(error)) from error


class CriticalEffort(serializers.Serializer):
    duration_s = serializers.FloatField(min_value=120, max_value=1200)
    watts = serializers.FloatField(min_value=1, max_value=2500)


@api_view(["POST"])
def compute_cp(request):
    form = CriticalEffort(data=request.data.get("efforts"), many=True, min_length=3, max_length=20)
    form.is_valid(raise_exception=True)
    result = critical_power([(r["duration_s"], r["watts"]) for r in form.validated_data])
    if result is None:
        raise serializers.ValidationError("Se requieren esfuerzos máximos de duraciones variadas y un ajuste identificable.")
    return Response(result)


@api_view(["GET"])
def compare(request, kind):
    keys = request.query_params.getlist("id")
    if len(keys) != 2 or keys[0] == keys[1] or not all(k.isdigit() for k in keys):
        raise serializers.ValidationError("Selecciona dos elementos diferentes.")
    values = []
    for key in keys:
        if kind == "segments":
            segment = get_object_or_404(RouteSegment.objects.select_related("analysis__activity"), pk=key)
            values.append({"title": f"{segment.analysis.activity.title} · {segment.number}",
                           "snapshot": segment.analysis.snapshot, **segment.metrics})
        else:
            ride = get_object_or_404(Activity.objects.select_related("latest"), pk=key, latest__isnull=False)
            values.append({"id": ride.pk, "title": ride.title, "snapshot": ride.latest.snapshot, **ride.latest.metrics})
    return Response(values)


@api_view(["GET"])
def compare_periods(request):
    results = []
    for prefix in ("a", "b"):
        start, stop = (parse_day(request.query_params.get(f"{prefix}_{suffix}")) for suffix in ("start", "end"))
        if start > stop:
            raise serializers.ValidationError("Cada fecha inicial debe preceder a la final.")
        activities = Activity.objects.filter(latest__isnull=False, started_at__date__range=(start, stop)).select_related("latest")
        reports = [item.latest for item in activities]
        result = {"title": f"{start:%d/%m/%Y} a {stop:%d/%m/%Y}", "sessions": len(reports),
                  "snapshot": {"athlete": {}, "physical": {}}}
        for key in ("duration_s", "moving_s", "distance_m", "ascent_m", "work_kj", "kcal"):
            values = [row.metrics[key] for row in reports if row.metrics.get(key) is not None]
            result[key] = sum(values) if values else None
        for key, duration_key in (("hr_mean", "timer_s"), ("mean_speed_mps", "moving_s"),
                                  ("power_mean_w", "timer_s"), ("power_wkg", "timer_s")):
            recorded = [(row.metrics[key], row.metrics.get(duration_key) or 0)
                        for row in reports if row.metrics.get(key) is not None]
            duration = sum(seconds for _, seconds in recorded)
            result[key] = sum(value * seconds for value, seconds in recorded) / duration if duration else None
        for key in ("body_kg", "headwind_mps", "ambient_c"):
            values = [row.snapshot["physical"][key] for row in reports if row.snapshot["physical"].get(key) is not None]
            result[key] = sum(values) / len(values) if values else None
        for source in ("measured", "estimated"):
            for seconds in (5, 30, 60, 300, 1200):
                candidates = [row.metrics.get(source + "_curve", {}).get(str(seconds)) for row in reports]
                result[f"{source}_{seconds}"] = max((value for value in candidates if value is not None), default=None)
        results.append(result)
    return Response(results)


class CalibrationForm(serializers.Serializer):
    calibration = serializers.ListField(child=serializers.IntegerField(min_value=1), min_length=1, max_length=15)
    validation = serializers.ListField(child=serializers.IntegerField(min_value=1), min_length=1, max_length=15)
    parameters = serializers.ListField(child=serializers.ChoiceField(["cda", "crr"]), min_length=1, max_length=2)
    robust = serializers.BooleanField(default=True)


@api_view(["GET", "POST"])
def calibration(request):
    if request.method == "GET":
        return Response(list(PowerCalibration.objects.order_by("-id").values(
            "id", "configuration_id", "result", "created_at", "calibration_ids", "validation_ids")[:40]))
    form = CalibrationForm(data=request.data)
    form.is_valid(raise_exception=True)
    values = form.validated_data
    first, second = map(set, (values["calibration"], values["validation"]))
    if first & second or len(set(values["parameters"])) != len(values["parameters"]):
        raise serializers.ValidationError("Usa actividades distintas para ajuste y validación y parámetros únicos.")
    rides = Activity.objects.filter(pk__in=first | second, latest__isnull=False).select_related("source", "latest")
    if len(rides) != len(first | second) or len({r.configuration_id for r in rides}) != 1:
        raise serializers.ValidationError("Todas las actividades deben pertenecer a la misma configuración de bicicleta.")
    groups = ([], [])
    try:
        for ride in rides:
            p = Parameters(**ride.latest.snapshot["physical"])
            group = groups[0 if ride.pk in first else 1]
            group.append(design(read_fit(fit_path(ride.source.sha256)), p))
        result = calibrate(*groups, values["parameters"], values["robust"])
    except ValueError as error:
        raise serializers.ValidationError(str(error)) from error
    row = PowerCalibration.objects.create(configuration_id=rides[0].configuration_id, result=result,
                                         calibration_ids=sorted(first), validation_ids=sorted(second))
    return Response({"id": row.pk, "configuration_id": row.configuration_id, "result": result}, status=201)

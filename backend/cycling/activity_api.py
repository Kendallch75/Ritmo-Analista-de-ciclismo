import numpy as np
from django.db import IntegrityError
from django.db.models import F, Prefetch
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import generics, serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from engine.analysis import interval
from engine.physics import Parameters

from .models import Activity, BicycleConfiguration, ProcessingJob, RouteSegment
from .serializers import ActivitySerializer, JobSerializer, ReanalysisSerializer, VersionSerializer, read_float
from .services import display_indexes, enqueue_file, fit_path, friendly_array, read_arrays


@ensure_csrf_cookie
def csrf_cookie(request):
    return JsonResponse({"ok": True})


def activity_queryset():
    return Activity.objects.select_related("source", "latest").prefetch_related(
        Prefetch("jobs", queryset=ProcessingJob.objects.order_by("-id")))


class ActivityList(generics.ListAPIView):
    serializer_class = ActivitySerializer

    def get_queryset(self):
        rows = activity_queryset()
        query = self.request.query_params.get("q", "").strip()
        return rows.filter(title__icontains=query) if query else rows


class ActivityDetail(generics.RetrieveUpdateAPIView):
    serializer_class = ActivitySerializer
    queryset = activity_queryset()
    http_method_names = ["get", "patch", "head", "options"]


@api_view(["POST"])
def import_files(request):
    uploads = request.FILES.getlist("files")
    if not uploads:
        raise serializers.ValidationError({"files": "Adjunta al menos un archivo FIT."})
    configuration = get_object_or_404(BicycleConfiguration, pk=request.data.get("configuration_id") or 1)
    result = []
    for upload in uploads:
        try:
            result.append(enqueue_file(upload, configuration))
        except ValueError as error:
            result.append({"filename": upload.name, "error": str(error)})
    return Response({"imports": result}, status=202)


@api_view(["GET"])
def download_fit(request, pk):
    activity = get_object_or_404(Activity.objects.select_related("source"), pk=pk)
    response = FileResponse(fit_path(activity.source.sha256).open("rb"), as_attachment=True,
                            filename=activity.source.filename)
    response["Cache-Control"] = "no-store"
    return response


class JobDetail(generics.RetrieveAPIView):
    serializer_class = JobSerializer
    queryset = ProcessingJob.objects.all()


def get_version(request, pk):
    activity = get_object_or_404(Activity.objects.select_related("latest"), pk=pk)
    selected = request.query_params.get("version")
    analysis = get_object_or_404(activity.versions, pk=selected) if selected else activity.latest
    if analysis is None:
        raise serializers.ValidationError("El análisis de esta actividad aún no está disponible.")
    return activity, analysis


@api_view(["GET", "POST"])
def versions(request, pk):
    activity = get_object_or_404(Activity, pk=pk)
    if request.method == "GET":
        return Response(VersionSerializer(activity.versions.order_by("-id"), many=True).data)
    form = ReanalysisSerializer(data=request.data)
    form.is_valid(raise_exception=True)
    options = dict(form.validated_data)
    if "configuration_id" in options:
        options["configuration_id"] = options["configuration_id"].pk
    try:
        job = ProcessingJob.objects.create(activity=activity, options=options)
    except IntegrityError:
        return Response({"detail": "Ya hay un análisis en curso para esta actividad."}, status=409)
    return Response(JobSerializer(job).data, status=202)


@api_view(["GET"])
def analysis_summary(request, pk, view):
    activity, version = get_version(request, pk)
    if view == "quality":
        data = version.quality
    elif view == "laps":
        data = list(activity.laps.values("number", "data"))
    elif view == "segments":
        data = [{"id": segment.id, **segment.metrics} for segment in version.segments.all()]
    else:
        data = VersionSerializer(version).data
    return Response(data)


@api_view(["GET"])
def records(request, pk):
    _, version = get_version(request, pk)
    cap = int(min(6000, max(100, read_float(request.query_params, "limit", 1200))))
    data = read_arrays(version)
    t = data["t"]
    start = read_float(request.query_params, "start", t[0])
    stop = read_float(request.query_params, "end", t[-1])
    if start > stop:
        raise serializers.ValidationError("El inicio debe preceder al final.")
    start_i, stop_i = np.searchsorted(t, [start, stop], side="left")
    stop_i = int(np.searchsorted(t, stop, side="right"))
    start_i, stop_i = max(0, int(start_i) - 1), min(len(t), stop_i + 1)
    power = np.r_[data["power"], np.nan]
    reference = power if np.any(np.isfinite(power)) else data["altitude"]
    if not np.any(np.isfinite(reference)):
        reference = np.arange(len(t), dtype=float)
    i = display_indexes(reference[start_i:stop_i], cap, start_i)
    j0, j1 = np.flatnonzero((data["spatial_t"] >= start) & (data["spatial_t"] <= stop))[[0, -1]] if (
        np.any((data["spatial_t"] >= start) & (data["spatial_t"] <= stop))) else (0, -1)
    j = display_indexes(data["spatial_alt"][j0:j1 + 1], cap, j0)
    if len(j) > 1:
        gaps = np.cumsum(~np.isfinite(data["spatial_t"]))
        crossed = np.r_[False, np.diff(gaps[j]) > 0]
    else:
        crossed = np.zeros(len(j), dtype=bool)
    temporal, spatial = {}, {}
    for key in ("t", "distance", "latitude", "longitude", "altitude", "speed", "heart_rate", "cadence",
                "temperature", "power", "measured", "estimated", "gravity", "rolling", "aero",
                "acceleration", "confidence", "cumulative_kcal"):
        values = data[key]
        padded = np.r_[values, np.nan] if len(values) < len(t) else values
        temporal[key] = friendly_array(padded[i])
    if len(i):
        position_valid = np.isfinite(data["latitude"]) & np.isfinite(data["longitude"])
        discontinuity = np.r_[False, (~data["valid"]) | ~position_valid[:-1] | ~position_valid[1:]]
        temporal["route_break"] = np.r_[False, np.diff(np.cumsum(discontinuity)[i]) > 0].tolist()
        signal_discontinuity = np.r_[False, ~data["valid"] | data["paused"]]
        temporal["signal_break"] = np.r_[False, np.diff(np.cumsum(signal_discontinuity)[i]) > 0].tolist()
    else:
        temporal["route_break"] = []
        temporal["signal_break"] = []
    for key in ("m", "alt", "gradient", "t"):
        spatial[key] = friendly_array(data["spatial_" + key][j])
    spatial["break"] = crossed.tolist()
    return Response({"temporal": temporal, "spatial": spatial, "origin": float(t[0])})


@api_view(["GET"])
def interval_stats(request, pk):
    _, version = get_version(request, pk)
    data = read_arrays(version)
    t = data["t"]
    domain = request.query_params.get("domain", "time")
    if domain not in {"time", "distance"}:
        raise serializers.ValidationError("El dominio debe ser time o distance.")
    axis = data["distance"] if domain == "distance" else t
    candidates = np.isfinite(axis)
    if not np.any(candidates):
        raise serializers.ValidationError("La distancia no está disponible.")
    axis, indexes = np.unique(axis[candidates], return_index=True)
    stamps = t[candidates][indexes]
    start = read_float(request.query_params, "start", axis[0])
    stop = read_float(request.query_params, "end", axis[-1])
    if start >= stop:
        raise serializers.ValidationError("Selecciona un intervalo de longitud positiva.")
    start_t, stop_t = np.interp([start, stop], axis, stamps)
    snapshot = version.snapshot
    result = interval(data, Parameters(**snapshot["physical"]), snapshot["athlete"], start_t, stop_t)
    sh, st = data["spatial_alt"], data["spatial_t"]
    points = np.flatnonzero((st >= start_t) & (st <= stop_t))
    if len(points) > 1:
        moves = np.diff(sh[points])
        moves = moves[np.diff(points) == 1]
        result["ascent_m"] = float(np.maximum(0, moves).sum())
        result["descent_m"] = float(np.maximum(0, -moves).sum())
    return Response({"start_t": start_t, "end_t": stop_t, "metrics": result})


@api_view(["GET"])
def segment_list(request):
    query = RouteSegment.objects.filter(analysis__activity__latest_id=F("analysis_id")).select_related(
        "analysis__activity").order_by("-analysis__activity__started_at", "number")
    category = request.query_params.get("type")
    if category:
        query = query.filter(type=category)
    from rest_framework.pagination import PageNumberPagination
    pager = PageNumberPagination()
    page = pager.paginate_queryset(query, request)
    return pager.get_paginated_response([{"id": s.id, "activity_id": s.analysis.activity_id,
                                          "activity_title": s.analysis.activity.title, **s.metrics} for s in page])

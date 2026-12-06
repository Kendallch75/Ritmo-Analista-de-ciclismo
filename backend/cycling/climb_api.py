from itertools import groupby

from django.db.models import F
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from engine.analysis import interval
from engine.climbs import climbs_from_segments
from engine.physics import Parameters

from .activity_api import get_version
from .models import RouteSegment
from .services import read_arrays

INTERVAL_ARRAYS = ["t", "distance", "speed_i", "hr_i", "valid", "paused", "moving", "power",
                   "measured", "estimated", "confidence", "coasting", "recorded_coasting"]


def version_climbs(version):
    rows = version.segments.values_list("id", "metrics")
    return climbs_from_segments({**metrics, "id": key} for key, metrics in rows)


def climb_metrics(version, climbs):
    if not climbs:
        return []
    data = read_arrays(version, INTERVAL_ARRAYS)
    snapshot = version.snapshot
    physical = Parameters(**snapshot["physical"])
    return [{**interval(data, physical, snapshot["athlete"], climb["start_t"], climb["end_t"]),
             **climb} for climb in climbs]


@api_view(["GET"])
def activity_climbs(request, pk):
    _, version = get_version(request, pk)
    return Response(climb_metrics(version, version_climbs(version)))


@api_view(["GET"])
def climb_list(request):
    category = request.query_params.get("category")
    rows = RouteSegment.objects.filter(analysis__activity__latest_id=F("analysis_id")).order_by(
        "-analysis__activity__started_at", "analysis_id", "number").values_list(
            "analysis_id", "analysis__activity_id", "analysis__activity__title", "id", "metrics")
    results = []
    for (_, activity_id, title), group in groupby(rows.iterator(), key=lambda row: row[:3]):
        climbs = climbs_from_segments({**metrics, "id": key} for _, _, _, key, metrics in group)
        results.extend({**climb, "activity_id": activity_id, "activity_title": title} for climb in climbs
                       if not category or climb["category"] == category)
    pager = PageNumberPagination()
    return pager.get_paginated_response(pager.paginate_queryset(results, request))


@api_view(["GET"])
def climb_compare(request):
    identifiers = request.query_params.getlist("id")
    if len(identifiers) != 2 or identifiers[0] == identifiers[1] or not all(key.isdigit() for key in identifiers):
        raise serializers.ValidationError("Selecciona dos subidas diferentes.")
    results = []
    for key in identifiers:
        anchor = get_object_or_404(RouteSegment.objects.select_related("analysis__activity"), pk=key)
        version = anchor.analysis
        matches = [climb for climb in version_climbs(version) if climb["id"] == anchor.id]
        if not matches:
            raise serializers.ValidationError("La subida seleccionada no está disponible.")
        climb = climb_metrics(version, matches)[0]
        results.append({**climb, "title": f"{version.activity.title} · Subida {climb['number']}",
                        "distance_m": climb["length_m"], "snapshot": version.snapshot})
    return Response(results)

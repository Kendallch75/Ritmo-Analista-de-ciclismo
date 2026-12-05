from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import ApplicationSettings, Athlete, AthleteMetricsHistory, Bicycle, BicycleConfiguration
from .serializers import (AthleteSerializer, BicycleSerializer, ConfigurationSerializer,
                          HistorySerializer, SettingsSerializer)
from .services import app_options, athlete_snapshot


@api_view(["GET", "PATCH"])
def athlete(request):
    person = get_object_or_404(Athlete, pk=1)
    form = AthleteSerializer(person, data=request.data, partial=True) if request.method == "PATCH" else AthleteSerializer(person)
    if request.method == "PATCH":
        form.is_valid(raise_exception=True)
        form.save()
    return Response({**form.data, "current": athlete_snapshot(timezone.localdate())})


@api_view(["GET", "POST"])
def history(request):
    if request.method == "GET":
        return Response(HistorySerializer(AthleteMetricsHistory.objects.filter(athlete_id=1), many=True).data)
    form = HistorySerializer(data=request.data)
    form.is_valid(raise_exception=True)
    snapshot = dict(form.validated_data)
    day = snapshot.pop("effective_on")
    created, new = AthleteMetricsHistory.objects.update_or_create(athlete_id=1, effective_on=day, defaults=snapshot)
    return Response(HistorySerializer(created).data, status=201 if new else 200)


@api_view(["GET", "PATCH"])
def settings_view(request):
    if request.method == "PATCH":
        form = SettingsSerializer(data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        row, _ = ApplicationSettings.objects.get_or_create(pk=1)
        values = dict(form.validated_data)
        for group in ("geometry", "readiness_weights", "recommendation_rules"):
            if group in values:
                values[group] = {**app_options()[group], **values[group]}
        row.values = {**row.values, **values}
        row.save(update_fields=["values"])
    return Response(app_options())


class Bicycles(generics.ListCreateAPIView):
    queryset = Bicycle.objects.order_by("name")
    serializer_class = BicycleSerializer


class BicycleDetail(generics.RetrieveUpdateAPIView):
    queryset = Bicycle.objects.all()
    serializer_class = BicycleSerializer


class Configurations(generics.ListCreateAPIView):
    queryset = BicycleConfiguration.objects.select_related("bicycle").order_by("bicycle__name", "name")
    serializer_class = ConfigurationSerializer


class ConfigurationDetail(generics.RetrieveUpdateAPIView):
    queryset = BicycleConfiguration.objects.select_related("bicycle")
    serializer_class = ConfigurationSerializer

from django.urls import path

from cycling import activity_api as a, climb_api as c, profile_api as p, training_api as t

urlpatterns = [
    path("api/csrf/", a.csrf_cookie),
    path("api/athletes/", p.athlete),
    path("api/athletes/metrics/", p.history),
    path("api/bicycles/", p.Bicycles.as_view()),
    path("api/bicycles/<int:pk>/", p.BicycleDetail.as_view()),
    path("api/bicycle-configurations/", p.Configurations.as_view()),
    path("api/bicycle-configurations/<int:pk>/", p.ConfigurationDetail.as_view()),
    path("api/activities/", a.ActivityList.as_view()),
    path("api/activities/import/", a.import_files),
    path("api/activities/compare/", t.compare, {"kind": "activities"}),
    path("api/activities/compare-periods/", t.compare_periods),
    path("api/activities/<int:pk>/", a.ActivityDetail.as_view()),
    path("api/activities/<int:pk>/file/", a.download_fit),
    path("api/activities/<int:pk>/records/", a.records),
    path("api/activities/<int:pk>/interval/", a.interval_stats),
    path("api/activities/<int:pk>/versions/", a.versions),
    path("api/activities/<int:pk>/reanalyze/", a.versions),
    *[path(f"api/activities/<int:pk>/{name}/", a.analysis_summary, {"view": name})
      for name in ("metrics", "segments", "quality", "laps")],
    path("api/jobs/<int:pk>/", a.JobDetail.as_view()),
    path("api/activities/<int:pk>/climbs/", c.activity_climbs),
    path("api/climbs/", c.climb_list),
    path("api/climbs/compare/", c.climb_compare),
    path("api/segments/", a.segment_list),
    path("api/segments/compare/", t.compare, {"kind": "segments"}),
    path("api/performance/critical-power/", t.compute_cp),
    *[path(f"api/performance/{name}/", t.performance, {"section": name})
      for name in ("ftp", "power-curve")],
    path("api/training/calendar/", t.calendar),
    path("api/training/calendar/<int:pk>/", t.PlanDetail.as_view()),
    path("api/training/simulation/", t.simulation),
    path("api/training/recovery/", t.recovery),
    path("api/training/load-conversion/", t.load_conversion),
    *[path(f"api/training/{name}/", t.training, {"section": name})
      for name in ("load", "fitness", "fatigue", "form", "readiness", "recommendations", "dashboard")],
    path("api/calibration/", t.calibration),
    path("api/settings/", p.settings_view),
]

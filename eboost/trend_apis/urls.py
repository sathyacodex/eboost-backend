from django.urls import path
from . import views

# from django.contrib import admin
# from django.urls import path, include

urlpatterns = [
    path("graphdata/<str:siteid>/<str:equipment_id>/", views.graphdata),
    path("live_values/<str:siteid>/<str:equipment_id>/", views.live_bp_values_v2),
    path("live_values_v2", views.latest_source_data),
    path("live_values_v3", views.live_bp_values_v3),
    path("live_values_v3/<str:customer>/", views.live_bp_values_v3),
    path("factory_api_v1", views.factory_api_v1),
    path("factory_api", views.factory_api_v2),
    path("weatherdata", views.fetch_weather_data),
    path("values/<str:siteid>/<str:equipment_id>/", views.datatable_values),
    path("values_v2/<str:siteid>/", views.datatable_values_v2),
    path("chargersummary/<str:siteid>/", views.connector_session_summary),
    path("deploy_trigger_lv", views.deploy_trigger_latest_values),
    path("disable_trigger_lv", views.disable_trigger_api),
    path("monthly_kwh/<str:siteid>/<str:equipment_id>/", views.monthly_kwh_generator),
    path(
        "monthly_engine_hours/<str:siteid>/<str:equipment_id>/",
        views.monthly_engine_hours,
    ),
    path(
        "monthly_kWh_customer/",
        views.monthly_kWh_customer,
    ),
]

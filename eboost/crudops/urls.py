from django.urls import path
from crudops import views

urlpatterns = [
    # Bluepillar view routes
    path(
        "insert_bpdata/<str:valuetype>/<str:customer>/<str:siteid>/",
        views.insert_bpdata,
    ),
    path(
        "insert_sensor_data/<str:customer>/",
        views.insert_sensor_data,
    ),
    # Sites related
    path("get_customersites", views.get_customersites),
    path("del_chargervendor/<str:vendorid>/", views.del_chargervendor),
    # DataTable and Records
    path("site_equipments/<str:siteid>/", views.datatable_equipment_info),
    path("insert_victrondata/<str:customer>/", views.insert_victrondata),
]

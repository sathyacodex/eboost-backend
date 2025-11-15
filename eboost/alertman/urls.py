from django.urls import path
from alertman import views

urlpatterns = [
    path("addalert/<str:customer>/", views.add_alert),
    path("addrecord/<str:customer>/", views.add_alertrecord),
    path(
        "alarmvalues/<str:customer>/<str:siteid>/<str:equipment_id>/<str:sourceid>/",
        views.get_alarmvalues,
    ),
    path("alarmrecords/", views.global_alertrecords),
    path("delete_alert/<str:alertid>/", views.delete_alert),
    path("getalertrecord/<str:customer>/<str:alertid>/", views.get_alertrecord),
]

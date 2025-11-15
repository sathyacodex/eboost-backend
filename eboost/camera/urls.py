from django.urls import path
from . import views

urlpatterns = [
    path("vehicle/list/<str:customerId>/", views.list_vehicles),
    path("vehicle/create/<str:customerId>/", views.create_vehicle),
    path("info/list/<str:customerId>/", views.list_camera_info),
    path("info/create/<str:customerId>/", views.create_camera_info),
    path("pictures/list/<str:customerId>/", views.list_camera_pictures),
    path(
        "pictures/listForDisplay/<str:customerId>/<str:truckId>/",
        views.list_camera_pictures_forDisplay,
    ),
    path("pictures/create/<str:customerId>/", views.create_camera_pictures),
]

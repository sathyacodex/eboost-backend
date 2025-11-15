from django.urls import path
from onboarding import views

urlpatterns = [
    path("addtenant", views.addtenant),
    path("deletetenant", views.deletetenant),
]

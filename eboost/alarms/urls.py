from django.urls import path
from . import views

urlpatterns = [
    path("create/", views.create_event),
    path("domain/", views.getDomainList),
    path("domainsFull/", views.getDomainFull),
    path("get_all_events/", views.get_all_events),
    path("filter-options/", views.get_filter_options),
    # path("test/", views.test_alarms),
    # path("save", views.save_alarms),
]

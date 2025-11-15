from django.urls import path
from . import views
from rest_framework.routers import DefaultRouter
# from .views import TicketViewSet

router = DefaultRouter()
# router.register("ticket", TicketViewSet, basename="ticket")


from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("",include(router.urls)),
    path(
        "send_report/",
        views.trigger_maint_email,
        name="maintenance report email",
    ),
    path(
        "create_ticket/",
        views.create_ticket,
        name="create_ticket"
    ),
    path(
        "ticket/<int:siteid>/<str:filter_type>/<int:filter_id>/",
        views.ticket,
    ),
    path(
        "ticket/<int:siteid>/",
        views.ticket,
    ),
    path(
        "ticket/",
        views.ticket,
    ),

    path(
        "maint_register/",
        views.maint_register,
    ),
    path(
        "maint_register/<int:regid>/",
        views.maint_register,
    ),
    path("global_maint_list/", views.global_maint_list),
    path("update_ticket/<int:ticketid>/", views.update_ticket_trigger),
    path("reply-or-note/", views.freshdesk_reply_or_note),
]
# urlpatterns = router.urls

from django.urls import path
from .views import chargersession
from .views import webhook_handler
from .views import chargerstatus
from .views import chargerlist
from .views import delete_charger
from .views import status_summary
from .views import detailed_summary

urlpatterns = [
    path("session/<str:chargerid>/", chargersession),
    path("webhookdata/", webhook_handler),
    path("status/<str:chargerid>/", chargerstatus),
    path("status_summary/<str:chargerid>/", status_summary),
    path("list/<str:siteid>/", chargerlist),
    path("delete/<str:chargerid>/", delete_charger),
    path("detailed_summary/<str:customer>/", detailed_summary),
]

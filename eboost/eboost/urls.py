from django.contrib import admin
from django.urls import path, include
from .oauth_providersettings import Auth0Login
from django.conf import settings

urlpatterns = [
    path("onboard/", include("onboarding.urls")),
    path("crud/", include("crudops.urls")),
    path("trend/", include("trend_apis.urls")),
    path("maintenance/", include("maintenance.urls")),
    path("reports/", include("reports.urls")),
    path("microapi/", include("micro_apis.urls")),
    path("alertman/", include("alertman.urls")),
    path("djangoadmin/", admin.site.urls),
    path("oauth/", include("dj_rest_auth.urls")),
    path("oauth/auth0/", Auth0Login.as_view(), name="auth0"),
    path("accounts/", include("allauth.urls")),
    path("customer/", include("tenant.urls")),
    path("charger/", include("charger.urls")),
    path("camera/", include("camera.urls")),
    path("apiprofile/", include("silk.urls", namespace="silk")),
    path("alarms/", include("alarms.urls")),
    path("telemetry/", include("telemetry.urls")),
]

# Debug Toolbar URLs - Only in development
if settings.DEBUG:
    import debug_toolbar
    urlpatterns = [
        path('__debug__/', include(debug_toolbar.urls)),
    ] + urlpatterns

handler404 = "client.views.page_not_found"

handler500 = "client.views.server_error"

handler403 = "client.views.custom_exception_handler"

handler401 = "client.views.custom_exception_handler"

# ==============================
# Filename: client/views. Contains page exceptions and handlers
# ==============================
import traceback
from django.shortcuts import render
from rest_framework.views import exception_handler
from rest_framework.decorators import api_view
from django.core.management import call_command
from rest_framework.response import Response


def page_not_found(request, exception=None):
    return render(request, "main/404.html", status=404)


def unhandled(request, exception):
    return render(request, "main/400.html", status=400)


def server_error(request, *args, **argv):
    return render(request, "main/500.html", status=500)


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None:
        response.data["status_code"] = response.status_code
        if response.status_code == 401:
            return render(context["request"], "main/401.html", status=401)
        elif response.status_code == 403:
            return render(context["request"], "main/403.html", status=403)

    traceback.print_exc()
    return render(context["request"], "main/unhandled.html", {})

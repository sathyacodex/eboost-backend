# ============
# File: Onboarding/views
# Def: Contains all the onboarding related views
# ============
import json
import logging

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAdminUser
from utils.functions import flexible_permissions

# django restapi - tenant creation endpoint
from rest_framework.response import Response
from rest_framework import status

from django.conf import settings
from django.contrib.auth.models import User
from django_tenants.utils import schema_context

from tenant.models import Tenant, Domain
from utils.functions import handle_customer_notfound
from utils.functions import validate_string_only

from rest_framework.permissions import IsAuthenticated
from oauthapp.views import SchemaAccessPermission

logger = logging.getLogger("django_error")
log_info = logging.getLogger("django")
"""
Function: addtenant
Def: Adding the tenant from Retool, gets tenant infos. If already not exist, the tenant will be created. 
Depends on what CONSTANTS file we use, the domain related info is picked from there.
"""


@api_view(["POST"])
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def addtenant(request):
    """
    CREATING LOCALHOST for local testing.
    If running locally, above domain.save() should already create localhost domain.
    Hence optionally run below domain obj again.
    """
    res = json.loads(request.body)
    # Always save the subdomain in lowercase and conv to str (double check)
    schema_name_raw = res.get("schema_name")
    # Since there's no serializer, handle field check manually
    if isinstance(schema_name_raw, str) and validate_string_only(schema_name_raw):
        schema_name_raw = schema_name_raw.lower()
    else:
        print(
            f"Condition: {isinstance(schema_name_raw, str)}, {validate_string_only(schema_name_raw)}"
        )
        return Response(
            f"schema_name '{schema_name_raw}'  is not valid",
            status=status.HTTP_400_BAD_REQUEST,
        )
    tenant = Tenant(
        schema_name=schema_name_raw,
        email=res.get("email"),
        address=res.get("address"),
        phone=res.get("phone"),
        name=res.get("name"),
        customer_logo=res.get("customer_logo"),
    )
    try:
        tenant.save()

        # Apply the trigger deployment command
        # This will create the triggers for latest_equipment_values
        async_deploy_triggers(tenant.schema_name)

    except Exception as e:
        logger.error(
            f"Failed to create '{schema_name_raw}' %s Requestbody: %s. Already exist?",
            e,
            res,
        )
        return Response(
            f"Request failed.Reason: {e}", status=status.HTTP_400_BAD_REQUEST
        )
    # refer: https://django-tenants.readthedocs.io/en/latest/use.html#creating-a-tenant

    view_status = {"status": f"Successfully created {schema_name_raw}"}
    return Response(view_status, status=status.HTTP_200_OK)


from django.core.management import call_command
import threading
import time


def async_deploy_triggers(schema_name):
    def delayed_deploy():
        time.sleep(2)
        call_command("deploy_latest_values_triggers", schema_name=schema_name)

    thread = threading.Thread(target=delayed_deploy)
    thread.daemon = True
    thread.start()


@api_view(["POST"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def deletetenant(request):
    """Delete an existing tenant/customer - for Admin"""
    res = json.loads(request.body)
    tenant = Tenant.objects.get(schema_name=str(res.get("tenant_name")).lower())
    tenant.delete()
    return Response({"status": "Successfully deleted"}, status=status.HTTP_200_OK)

import logging

# django imports
from django_tenants.utils import schema_context

# DRF views
from rest_framework.response import Response
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    permission_classes,
)
from rest_framework.permissions import IsAuthenticated, IsAdminUser

from client.serializers import SitesSerializer
from client.models import Sites
from tenant.models import LocalUserAccounts
from utils.functions import handle_customer_notfound
from .serializers import LocalUserAccountsSerializer

from oauthapp.views import SchemaAccessPermission
from utils.functions import flexible_permissions

# logging for saving info
logger = logging.getLogger("django")
logger_error = logging.getLogger("django_error")


@api_view(["GET", "PATCH"])
@flexible_permissions([IsAuthenticated])
def userinfo(request):
    """Returns current user details"""
    # Looks in 'public' schema first, no need of 'with_schema
    user_model = request.user
    if request.method == "GET":
        serializer = LocalUserAccountsSerializer(user_model)
        return Response(serializer.data)
    elif request.method == "PATCH":
        serializer = LocalUserAccountsSerializer(
            user_model, data=request.data, partial=True
        )
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        else:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET", "POST", "DELETE"])
@handle_customer_notfound
@flexible_permissions([IsAdminUser])
def retrieve_update_del_site(request, customer, siteid):
    """Retrieve/Update/Delete an *existing* Site - by Admin members"""
    with schema_context(customer):
        site_obj = Sites.objects.get(id=siteid)
        if request.method == "GET":
            serializer = SitesSerializer(site_obj, many=False)
            return Response(serializer.data)
        elif request.method == "POST":
            serializer = SitesSerializer(site_obj, data=request.data)
            if serializer.is_valid():
                serializer.save()
                logger.info(
                    "Updated a site for customer: '%s', site_id: %s, data: %s \n",
                    customer,
                    siteid,
                    serializer.data,
                )
                return Response(serializer.data, status=status.HTTP_200_OK)
            elif serializer.errors:
                logger_error.error(
                    "Error updating site, '%s' , site_id: %s, data: %s \n",
                    customer,
                    siteid,
                    serializer.data,
                )
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        elif request.method == "DELETE":
            site_obj.delete()
            logger.info("Site deleted! '%s', site_id: %s \n")
            return Response(
                {"status": "Deleted successfully"}, status=status.HTTP_200_OK
            )


@api_view(["GET", "POST"])
@handle_customer_notfound
@flexible_permissions([IsAdminUser])
def list_create_site(request, customer):
    """Creates a new site for 'Customer' by Admin"""
    with schema_context(customer):
        site_obj = Sites.objects.all()
        if request.method == "POST":
            serializer = SitesSerializer(data=request.data)
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data, status=status.HTTP_201_CREATED)
        elif request.method == "GET":
            serializer = SitesSerializer(site_obj, many=True)
            return Response(serializer.data)

@api_view(["GET"])
@flexible_permissions([IsAuthenticated])
def customer_email_list(request):
    """Returns list of emails for users with matching schema or 'ALL'"""
    has_access_to = request.user.schema
    if has_access_to == "ALL":
        # If user has access to all schemas, return emails from the requested schema
        emails = LocalUserAccounts.objects.filter(schema__in=[request.requested_schema]).values_list(
            "email", flat=True
        )
    else:
        # If user has access to a specific schema, return emails from that schema
        emails = LocalUserAccounts.objects.filter(schema=has_access_to).values_list(
            "email", flat=True
        )
    return Response(list(emails))
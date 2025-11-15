# ==========
# File: crudops/views / crudops api file
# Desc: Contains all API views for admins and customers related to the site
# =========
from django.utils import timezone
from dateutil import parser
import datetime
import requests
import dateutil.parser
from loguru import logger

from django.db import IntegrityError

import logging
import dateutil.parser as dt
from rest_framework.response import Response
from rest_framework import status
from django.http import JsonResponse
from rest_framework.decorators import (
    api_view,
    permission_classes,
)
from django.db.models import Q

from django.db import connection
from django_tenants.utils import schema_context
from django.core.exceptions import ObjectDoesNotExist

from utils.functions import flexible_permissions
from client.serializers import (
    SitesInfoSerializer,
)
from maintenance.serializers import RegisterSerializer, TicketsSerializer
from rest_framework.permissions import IsAuthenticated, IsAdminUser, AllowAny
from tenant.models import Tenant
import CONSTANTS

from client.models import DataTable
from .models import Tickets,Register
from client.models import Sites
from django.db import transaction

# django exceptions
from oauthapp.views import SchemaAccessPermission
from django.utils.timezone import now
from django.db.models import Max, F
from django.shortcuts import get_object_or_404

# import support functions
from utils import functions

from utils.functions import handle_customer_notfound


@api_view(["POST"])
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def trigger_maint_email(request):
    """Gets email text, dest email from form and trigger lambda"""
    functions.aws_email_trigger(
        payload=request.data, function_name="Maint_Report_email"
    )
    return Response("Email being sent", status=status.HTTP_200_OK)


@api_view(["POST"])
# @flexible_permissions([IsAuthenticated,SchemaAccessPermission])
@handle_customer_notfound
def create_ticket(request, ticket_id=None):
    """Handles Freshdesk webhook data to update a register and create a ticket."""
    webhook_data = request.data.get("freshdesk_webhook")
    if not webhook_data:
        return Response(
            {"error": "Missing Freshdesk webhook data."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    # Collecting fields needed for Resgiter table update
    ticket_id = webhook_data.get("ticket_id")
    customer_schema = webhook_data.get("ticket_cf_customer")
    if webhook_data.get("ticket_status") == "Closed":
        # From Freshdesk, if Ticket is being closed - take Enginehour from
        # ticket_cf_engine_hour_when_service_is_done
        # else take ticket_cf_last_service_in_hours599406
        last_service_hour = webhook_data.get("ticket_cf_engine_hour_when_service_is_done")
    else:
        last_service_hour = webhook_data.get("ticket_cf_last_service_in_hours599406")
    register_id = webhook_data.get("ticket_cf_register_id")

    if not register_id:
        logger.error("Missing register_id")
        return Response(
            {"error": "Missing register ID."}, status=status.HTTP_400_BAD_REQUEST
        )

    with schema_context(customer_schema):
        try:
            with transaction.atomic():
                # Updating the intiail_value in Resgiter with last_service_hour
                register = Register.objects.select_for_update().get(
                    register_id=register_id
                )
                register.initial_value = last_service_hour
                register.save()
                logger.info(
                    f"Register intial_value has been updated for:{customer_schema}, Register:{register_id}"
                )

                serializer = TicketsSerializer(data=webhook_data)
                if serializer.is_valid():
                    serializer.save()
                    return Response(serializer.data, status=status.HTTP_201_CREATED)
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Register.DoesNotExist:
            logger.error(f"Register not found for reqister_id: {register_id}, customer: {customer_schema}")
            return Response(
                {"error": "Register not found."}, status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            logger.error(f"Error processing webhook: {e}")
            return Response(
                {"Error processing webhook": e},
                status=status.HTTP_400_BAD_REQUEST,
            )


@api_view(["GET", "DELETE"])
@flexible_permissions([IsAuthenticated,SchemaAccessPermission])
@handle_customer_notfound
def ticket(request, siteid=None, filter_type=None, filter_id=None):
    """Gets email text, dest email from form and trigger lambda"""
    with schema_context(request.requested_schema):
        if request.method == "GET":
            if filter_type and filter_id:
                if filter_type == "ticket_id":
                    task = (
                        Tickets.objects.filter(ticket_id=filter_id, site_id=siteid)
                        .order_by("-updated_at")
                        .first()
                    )
                    if not task:
                        return Response(None, status=status.HTTP_404_NOT_FOUND)
                    serializer = TicketsSerializer(task, many=False)
                    return Response(serializer.data, status=status.HTTP_200_OK)
                elif filter_type == "register_id":
                    task = (
                        Tickets.objects.filter(maint_register_id=filter_id, site_id=siteid)
                        .order_by("-updated_at")
                        .first()
                    )
                    if not task:
                        return Response(None, status=status.HTTP_404_NOT_FOUND)
                    serializer = TicketsSerializer(task, many=False)
                    return Response(serializer.data, status=status.HTTP_200_OK)
                return None
            elif not siteid:
                task = Tickets.objects.all()
                serializer = TicketsSerializer(task, many=True)
                return Response(serializer.data, status=status.HTTP_200_OK)

            elif siteid:
                task = Tickets.objects.filter(site_id=siteid)
                serializer = TicketsSerializer(task, many=True)
                return Response(serializer.data, status=status.HTTP_200_OK)
            return None
        elif request.method == "DELETE":
            if filter_type and filter_id:
                if filter_type == "register_id":
                    task = Tickets.objects.filter(
                        maint_register_id=filter_id, site_id=siteid
                    )
                    if not task:
                        return Response(None, status=status.HTTP_404_NOT_FOUND)
                    task.delete()
                    return Response("Ticket Deleted Successfully", status=status.HTTP_200_OK)
                return None
            return None
        return None

from django.utils.decorators import method_decorator
from rest_framework import viewsets


#  @method_decorator(flexible_permissions([IsAuthenticated, SchemaAccessPermission]), name='dispatch')
# @method_decorator(handle_customer_notfound, name='dispatch')
# class TicketViewSet(viewsets.ViewSet):
#     # def get_permissions(self):
#     #     if self.action == 'create' or self.action == 'list':
#     #         return [AllowAny()]
#     #     return [IsAuthenticated(), SchemaAccessPermission()]
#
#     def create(self, request):
#         """Handles Freshdesk webhook data to update a register and create a ticket."""
#         webhook_data = request.data.get("freshdesk_webhook")
#         if not webhook_data:
#             return Response(
#                 {"error": "Missing Freshdesk webhook data."},
#                 status=status.HTTP_400_BAD_REQUEST,
#             )
#
#         ticket_id = webhook_data.get("ticket_id")
#         customer_schema = webhook_data.get("ticket_cf_customer")
#         if webhook_data.get("ticket_status") == "Closed":
#             last_service_hour = webhook_data.get("ticket_cf_engine_hour_when_service_is_done")
#         else:
#             last_service_hour = webhook_data.get("ticket_cf_last_service_in_hours599406")
#
#         register_id = webhook_data.get("ticket_cf_register_id")
#
#         if not register_id:
#             logger.error("Missing register_id")
#             return Response(
#                 {"error": "Missing register ID."}, status=status.HTTP_400_BAD_REQUEST
#             )
#
#         with schema_context(customer_schema):
#             try:
#                 with transaction.atomic():
#                     register = Register.objects.select_for_update().get(
#                         register_id=register_id
#                     )
#                     register.initial_value = last_service_hour
#                     register.save()
#                     logger.info(
#                         f"Register intial_value updated for {customer_schema}, Register {register_id}"
#                     )
#
#                     serializer = TicketsSerializer(data=webhook_data)
#                     if serializer.is_valid():
#                         serializer.save()
#                         return Response(serializer.data, status=status.HTTP_201_CREATED)
#                     return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
#             except Register.DoesNotExist:
#                 logger.error(f"Register not found for register_id: {register_id}, customer: {customer_schema}")
#                 return Response(
#                     {"error": "Register not found."}, status=status.HTTP_404_NOT_FOUND
#                 )
#             except Exception as e:
#                 logger.error(f"Error processing webhook: {e}")
#                 return Response(
#                     {"Error processing webhook": str(e)},
#                     status=status.HTTP_400_BAD_REQUEST
#                 )
#
#     def list(self, request):
#         siteid = request.query_params.get("siteid")
#         filter_type = request.query_params.get("filter_type")
#         filter_id = request.query_params.get("filter_id")
#
#         with schema_context(request.requested_schema):
#             # Taking Common queryset with joins
#             queryset = Tickets.objects.select_related("site", "maint_register")
#
#             if siteid:
#                 queryset = queryset.filter(site_id=siteid)
#
#             if filter_type and filter_id:
#                 if filter_type == "ticket_id":
#                     task = queryset.filter(ticket_id=filter_id).order_by("-updated_at").first()
#                 elif filter_type == "register_id":
#                     task = queryset.filter(maint_register_id=filter_id).order_by("-updated_at").first()
#                 else:
#                     task = None
#
#                 if not task:
#                     return Response(None, status=status.HTTP_404_NOT_FOUND)
#
#                 serializer = TicketsSerializer(task)
#                 return Response(serializer.data)
#
#             tasks = queryset.all()
#             serializer = TicketsSerializer(tasks, many=True)
#             return Response(serializer.data)
#
#     def destroy(self, request, pk=None):
#         """Handles DELETE request for a ticket with register_id."""
#         site_id = request.query_params.get("siteid")
#         filter_type = request.query_params.get("filter_type")
#         filter_id = request.query_params.get("filter_id")
#
#         with schema_context(request.requested_schema):
#             if filter_type == "register_id" and filter_id:
#                 task = Tickets.objects.filter(maint_register_id=filter_id, site_id=site_id)
#                 if not task.exists():
#                     return Response(None, status=status.HTTP_404_NOT_FOUND)
#                 task.delete()
#                 return Response("Ticket Deleted Successfully", status=status.HTTP_200_OK)
#
#         return Response("Invalid delete request", status=status.HTTP_400_BAD_REQUEST)


@api_view(["POST", "GET", "PATCH", "DELETE"])
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def maint_register(request, regid=None):
    """Creates a maint record"""
    with schema_context(request.requested_schema):
        if request.method == "POST":
            try:
                serializer = RegisterSerializer(data=request.data)
                if serializer.is_valid():
                    serializer.save()
                    return Response(serializer.data, status=status.HTTP_201_CREATED)
            except IntegrityError:
                return Response(
                    "A repetitive alarm for this site and equipment already exists",
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        elif request.method == "GET":
            tasks = Register.objects.all()
            serializer = RegisterSerializer(tasks, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)
        elif request.method == "PATCH":
            try:
                reg_obj = Register.objects.get(register_id=regid)
                serializer = RegisterSerializer(
                    reg_obj, data=request.data, partial=True
                )
                if serializer.is_valid():
                    serializer.save()
                    return Response(serializer.data, status=status.HTTP_200_OK)
            except ObjectDoesNotExist:
                return Response(
                    "Requested register_id not found", status=status.HTTP_404_NOT_FOUND
                )
        elif request.method == "DELETE":
            try:
                tasks = Register.objects.get(register_id=regid)
                tasks.delete()
                return Response(
                    "Register Deleted Successfully", status=status.HTTP_200_OK
                )
            except ObjectDoesNotExist:
                return Response(
                    "Requested register_id not found", status=status.HTTP_404_NOT_FOUND
                )


@api_view(["GET"])
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def global_maint_list(request):
    """Returns all alarm records across all customers"""
    combined_data = {}
    tenants = Tenant.objects.all()
    for tenant in tenants:
        schema_name = tenant.schema_name
        with schema_context(schema_name):
            tasks = Register.objects.all()
            serialzer = RegisterSerializer(instance=tasks, many=True)
            combined_data[schema_name] = serialzer.data
    return Response(combined_data, status=status.HTTP_200_OK)


@api_view(["POST"])
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def update_ticket_trigger(request, ticketid):
    """Gets email text, dest email from form and trigger lambda"""
    response = functions.update_freshdesk_ticket(
        payload=request.data, ticketid=ticketid
    )
    return Response(response.text, status=response.status_code)


@api_view(["POST"])
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def freshdesk_reply_or_note(request):
    """
    API to send a reply or add a note to a Freshdesk ticket.
    Expects ticket_id, content, and type ('reply' or 'note') from the React frontend.
    """
    ticket_id = request.data.get("ticket_id")
    content = request.data.get("content")  # HTML body content
    action_type = request.data.get("type")  # "reply" or "note"

    if not ticket_id or not content or not action_type:
        return Response({"error": "Missing required fields"}, status=400)

    headers = {
        "Authorization": CONSTANTS.FRESHDESK_TOKEN,
        "Content-Type": "application/json",
    }

    base_url = CONSTANTS.FRESHDESK_API_ENDPOINT.rstrip("/")  # Ensure no trailing slash

    if action_type == "reply":
        url = f"{base_url}/{ticket_id}/reply"
        payload = {"body": content, "cc_emails": request.data.get("cc_emails", [])}
    elif action_type == "note":
        url = f"{base_url}/{ticket_id}/notes"
        payload = {"body": content, "private": request.data.get("private", True)}
    else:
        return Response({"error": "Invalid type. Use 'reply' or 'note'."}, status=400)

    print(f"Making request to: {url}")  # Debugging log

    try:
        response = requests.post(url, json=payload, timeout=15, headers=headers)
        response.raise_for_status()  # Raise an error for 4xx/5xx responses
        return Response({"success": "Action completed successfully"}, status=200)
    except requests.exceptions.RequestException as e:
        return Response({"error": str(e)}, status=500)

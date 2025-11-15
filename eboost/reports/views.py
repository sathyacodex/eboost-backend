# ==========
# File: crudops/views / crudops api file
# Desc: Contains all API views for admins and customers related to the site
# =========
from loguru import logger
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


from micro_apis.serializers import BasicSiteSerializer
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from utils.functions import flexible_permissions
from tenant.models import Tenant
import CONSTANTS

from client.models import DataTable
from maintenance.models import Register, Tickets
from client.models import Sites
from django.db import transaction

# django exceptions
from oauthapp.views import SchemaAccessPermission
from django.utils.timezone import now
from django.db.models import Max, F
from django.shortcuts import get_object_or_404
from tenant.models import Tenant

# import support functions
from utils import functions

from utils.functions import handle_customer_notfound
# importss
from django.http import JsonResponse, HttpResponse
import traceback
from sharedapp.models import ReportSchedule,ReportTemplate
from redmail import gmail
import os
from django.conf import settings
import json
import requests
from django.test import RequestFactory
factory = RequestFactory()

@api_view(["POST"])
@flexible_permissions([IsAdminUser])
def global_datatable_report(request):
    """Returns live_bp_values of all sites/equipments under a customer"""
    current_utc_time = now()  # Use Django's timezone-aware `now()`
    response_data = []
    combined_data = []
    target_value_name = request.data.get("target_value_name", "Engine Hours")
    tenants = Tenant.objects.all()
    for tenant in tenants:
        schema_name = tenant.schema_name
        with schema_context(schema_name):
            try:
                # Get all sites associated with the customer
                sites_queryset = Sites.objects.all()
                sites = list(sites_queryset.values_list("id", flat=True))
            except Exception as e:
                return Response(
                    {"detail": f"Error fetching sites: {str(e)}"},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )
            serializer = BasicSiteSerializer(sites_queryset, many=True)
            site_details_map = {site["id"]: site for site in serializer.data}
            # Initialize response with site details for all sites
            response_data = [
                {
                    "site_id": site_id,
                    "site_details": site_details_map.get(site_id, {}),
                    "equipment_data": [],
                }
                for site_id in sites
            ]

            # Fetch latest timestamps for all equipment across filtered sites
            try:
                latest_data = (
                    DataTable.objects.filter(site_id__in=sites, equipment_id__isnull=False)
                    .values("site_id", "equipment_id")
                    .annotate(latest_value_datetime=Max("value_datetime"))
                )
            except Exception as e:
                return Response(
                    {"detail": f"Error fetching latest data: {str(e)}"},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

            # If there's no data in DataTable, return the response with just site details
            if not latest_data:
                logger.info(f"No data found in DataTable. customer: {schema_name}")
                # return Response(response_data, status=status.HTTP_200_OK)
                continue

            # Build a Q object to filter all data matching the latest timestamps
            filters = Q()
            for item in latest_data:
                filters |= Q(
                    site_id=item["site_id"],
                    equipment_id=item["equipment_id"],
                    value_datetime=item["latest_value_datetime"],
                    value_name=target_value_name,
                )

            # Fetch all data matching the filters in one query
            try:
                all_data = DataTable.objects.filter(filters)
            except Exception as e:
                return Response(
                    {"detail": f"Error fetching data: {str(e)}"},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

            # Create a map of site_id to response object for easier updating
            response_map = {item["site_id"]: item for item in response_data}

            # Organize data into the response structure
            for entry in all_data:
                site_id = entry.site_id
                equipment_id = entry.equipment_id
                value_datetime = entry.value_datetime

                if not value_datetime:
                    continue

                time_difference = current_utc_time - value_datetime
                live_flag = (
                    "live"
                    if time_difference.total_seconds() < 45 * 60
                    else "last-known-data"
                )

                # Find the existing equipment data or create new
                equipment_data = response_map[site_id]["equipment_data"]
                equipment_entry = next(
                    (
                        item
                        for item in equipment_data
                        if item["equipment_id"] == equipment_id
                    ),
                    None,
                )
                
                if not equipment_entry:
                    equipment_entry = {
                        "equipment_id": equipment_id,
                        "LiveStatus": live_flag,
                        "data": [],
                    }
                    equipment_data.append(equipment_entry)

                equipment_entry["data"].append(
                    {
                        "value_name": entry.value_name,
                        "value": entry.value,
                        "value_datetime": entry.value_datetime,
                        "source_id": entry.source_id,
                        "equipment_name": entry.equipment_name,
                        "equipment_id": entry.equipment_id,
                        "site": entry.site_id,
                    }
                )

            
                # combined_data.append({schema_name: equipment_entry})
            # If we need reponse under customer name, use below reponse
            combined_data.append({schema_name: response_data})
    return Response(combined_data, status=status.HTTP_200_OK)





# ==========
# File: crudops/views / crudops api file
# Desc: Contains all API views for admins and customers related to the site
# =========
from datetime import timezone, datetime
import logging
import json
import dateutil.parser as dt
from django.db import connection

from rest_framework.response import Response
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    permission_classes,
)
from django.http import JsonResponse, HttpResponse
from django.utils import timezone as dj_timezone
from datetime import timedelta
from django.conf import settings
import requests
import os
import traceback
import time
from redmail import gmail
from django.utils.timezone import now
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from django_tenants.utils import schema_context
from utils.functions import flexible_permissions
## MODEL IMPORTS
from client.models import Sites
from client.serializers import (
    SitesInfoSerializer,
    VictronDataSerializer,
)
from client.serializers import SiteEquipmentSerializer
from client.serializers import WholeDataTableSerializer
from client.models import DataTable
from sharedapp.models import ChargerVendor
from tenant.models import Tenant
import CONSTANTS
# django exceptions
from oauthapp.views import SchemaAccessPermission
from utils.functions import handle_customer_notfound

logger = logging.getLogger("django")

#gmail related
gmail.username = CONSTANTS.EMAIL_ADDR
gmail.password = CONSTANTS.EMAIL_PASS


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated,SchemaAccessPermission])
def get_customersites(request):
    """
    If logged in, returns all Sites with details of a customer.
    """
    requested_schema = request.requested_schema
    with schema_context(requested_schema):
        tasks = Sites.objects.all()
        serializer = SitesInfoSerializer(tasks, many=True)
        return Response(serializer.data)


# NOTE: del_chargervendor need updates


@api_view(["DELETE"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated,SchemaAccessPermission])
def del_chargervendor(request, vendorid):
    """
    Deletes a vendor if requested by admin *if* the same not used by other sites.
    """
    vendorid = int(vendorid)
    try:
        tenant = Tenant.objects.all().first().name
    except:
        return Response(
            {"status": "No Tenants found!"}, status=status.HTTP_400_BAD_REQUEST
        )

    with schema_context(tenant):
        task = ChargerVendor.objects.get(id=vendorid)
        try:
            task.delete()
            return Response(
                {"status": "deleted vendor success!"}, status=status.HTTP_200_OK
            )
        except Exception as e:
            return Response(
                {"status": "could not delete vendor, used by other site(s)"},
                status=status.HTTP_400_BAD_REQUEST,
            )


@api_view(["POST"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated,SchemaAccessPermission])
def insert_bpdata_v2(request, valuetype, customer, siteid):
    """
    v2 creates an array of DataTable objects and then give it to bulk_create
    """
    all_values = request.data
    equipment_details = all_values.pop(-1)["EquipmentDetails"]

    with schema_context(customer):
        data_instances = []
        for record in all_values:
            value_datetime_datetime = record.pop("DateTime")
            for value_name_name, valuename_value in record.items():
                equipment_name = equipment_details["EquipmentName"]
                equipment_id = equipment_details["EquipmentId"]
                # refer: https://docs.djangoproject.com/en/4.2/ref/models/querysets/#bulk-create
                data_instances.append(
                    DataTable(
                        # FIXME: source_id should be passed from the source itself
                        value_name=value_name_name,
                        value=valuename_value,
                        value_datetime=value_datetime_datetime,
                        value_type=valuetype,
                        site_id=siteid,
                        source_id="bluepillar",
                        equipment_name=equipment_name,
                        equipment_id=equipment_id,
                    )
                )
        try:
            DataTable.objects.bulk_create(data_instances)
            logger.info(
                "Successfully created records for site: %s, equipment: %s, type: %s",
                siteid,
                equipment_details["EquipmentId"],
                valuetype,
            )
            return Response(status=status.HTTP_200_OK)

        except Exception as e:
            logger.info(
                "Error while creating records: %s site: %s, equipment: %s",
                e,
                siteid,
                equipment_details["EquipmentId"],
            )
            return Response(status=status.HTTP_400_BAD_REQUEST)


@api_view(["POST"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated,SchemaAccessPermission])
def insert_bpdata(request, valuetype, customer, siteid):
    """
    From BluepillarData Lambda, data is pushed to appropriate tenant via this view.
    """
    all_values = request.data
    equipment_details = all_values.pop(-1)["EquipmentDetails"]
    for record in all_values:
        value_datetime_datetime = record.pop("DateTime")
        for value_name_name, valuename_value in record.items():
            value_name = value_name_name
            value = valuename_value
            # refer: https://docs.djangoproject.com/en/4.2/ref/models/querysets/#bulk-create
            with schema_context(customer):
                DataTable.objects.bulk_create(
                    [
                        # FIXME: source_id should be passed from the source itself
                        DataTable(
                            value_name=value_name,
                            value=value,
                            value_datetime=value_datetime_datetime,
                            value_type=valuetype,
                            site_id=siteid,
                            source_id="bluepillar",
                            equipment_name=equipment_details["EquipmentName"],
                            equipment_id=equipment_details["EquipmentId"],
                        )
                    ]
                )
    return Response(status=status.HTTP_200_OK)


@api_view(["POST"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated,SchemaAccessPermission])
def insert_sensor_data(request, customer):
    """Inserts data from MQTT via POST"""
    records = request.data
    with schema_context(customer):
        for record in records:
            value = record.get("value")
            value_datetime = datetime.fromisoformat(record.get("value_datetime"))
            DataTable.objects.update_or_create(
                value=value,
                value_datetime=value_datetime,
                source_id="BCH-Fuel",
                defaults=record,  # if exist, update with values in 'records'
            )
        print(connection.queries)
        return Response({"message": "Records processed."}, status=status.HTTP_200_OK)


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated,SchemaAccessPermission])
def datatable_equipment_info(request, siteid):
    """API for getting data under General tab from the django dashboard. Request needs subdomain"""
    with schema_context(request.requested_schema):
        tasks = (
            DataTable.objects
            .filter(site_id=siteid, equipment_name__isnull=False)
            .order_by("equipment_id")
            .distinct("equipment_id")
            .values("equipment_id", "equipment_name", "source_id")
        )
        return Response(list(tasks), status=status.HTTP_200_OK)


@api_view(["POST"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated,SchemaAccessPermission])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def insert_victrondata(request, customer):
    """API to collect and store victron battery info in datatable"""
    res = request.data
    with schema_context(customer):
        serializer = VictronDataSerializer(data=res, many=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        elif serializer.errors:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        return None
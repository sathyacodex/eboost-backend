import logging
from datetime import datetime, timedelta
from django.utils import timezone
from utils.functions import handle_customer_notfound

from rest_framework.response import Response
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    permission_classes,
)
from rest_framework.permissions import IsAdminUser
from django_tenants.utils import schema_context

# Serializers
from alertman.models import Alerts, Records
from alertman.serializers import AlertsSerializer, RecordSerializer
from client.models import DataTable
from client.serializers import DataTableSerializer
from utils.functions import remove_ids
from tenant.models import Tenant
from oauthapp.views import SchemaAccessPermission

# Models

## Configure loggers
logger_error = logging.getLogger("django_error")
logger = logging.getLogger("django")


@api_view(["POST"])
@permission_classes([IsAdminUser])
def add_alert(request, customer):
    """Add alert view for adding and editing alerts"""
    data = remove_ids(request.data)
    # Removes 'id' from querystring for making unique=True work
    try:
        with schema_context(customer):
            try:
                alert_record = Alerts.objects.get(
                    site_id=data.get("site"), alertid=data.get("alertid")
                )
                serializer = AlertsSerializer(instance=alert_record, data=data)
                if serializer.is_valid():
                    serializer.save()
                    return Response(
                        {"status": "successfully updated!"}, status=status.HTTP_200_OK
                    )
                else:
                    return Response(
                        serializer.errors, status=status.HTTP_400_BAD_REQUEST
                    )
            except Alerts.DoesNotExist:
                serializer = AlertsSerializer(data=data)
                if serializer.is_valid():
                    serializer.save()
                    return Response(serializer.data, status=status.HTTP_201_CREATED)
                elif serializer.errors:
                    return Response(
                        serializer.errors, status=status.HTTP_400_BAD_REQUEST
                    )
    except Exception as e:
        return Response(f"Error: {e}", status=status.HTTP_400_BAD_REQUEST)


@api_view(["POST"])
@permission_classes([IsAdminUser])
def get_alarmvalues(request, customer, siteid, equipment_id, sourceid):
    """Returns last known 'value' of requested 'value_name'"""
    valuenames = request.data["values"]
    with schema_context(customer):
        # gets last known "value_datetime" for given value_name, site_id, equipment_id
        try:
            last_known_datetime = (
                DataTable.objects.filter(
                    site_id=siteid,
                    equipment_id=equipment_id,
                    value_name__in=valuenames,
                    source_id=sourceid,
                )
                .latest("value_datetime")
                .value_datetime
            )
        except DataTable.DoesNotExist:
            logger_error.error(
                "No alarmvalues: Customer: '%s', siteid: '%s', source: '%s' \n",
                customer,
                siteid,
                sourceid,
            )
            return Response(
                f"No alarmvalues: '{customer}', siteid: '{siteid}', source: '{sourceid}'",
                status=status.HTTP_400_BAD_REQUEST,
            )
        # gets the actual "value" for the provided "value_name" in given "value_datetime", "equipment_id"
        try:
            tasks = DataTable.objects.filter(
                value_datetime=last_known_datetime.isoformat(),
                value_name__in=valuenames,
                source_id=sourceid,
                site_id=siteid,
                equipment_id=equipment_id,
            )
            serializer = DataTableSerializer(tasks, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except DataTable.DoesNotExist:
            return Response(
                f"No alarmvalues: '{customer}', siteid: '{siteid}', source: '{sourceid}'",
                status=status.HTTP_400_BAD_REQUEST,
            )


@api_view(["GET"])
@permission_classes([IsAdminUser])
def global_alertrecords(request):
    """Returns all alarm records across all customers"""
    combined_data = {}
    tenants = Tenant.objects.all()
    for tenant in tenants:
        schema_name = tenant.schema_name
        with schema_context(schema_name):
            alarmssobj = Records.objects.all()
            alarmsinfo = RecordSerializer(instance=alarmssobj, many=True).data
            combined_data[schema_name] = alarmsinfo
    return Response(combined_data, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([IsAdminUser])
def get_alertrecord(request, customer, alertid):
    """Returns the last known (latest by timestamp) alert record for a given 'alertid'"""
    with schema_context(customer):
        try:
            lastrecord = Records.objects.filter(alert_id=alertid).latest("timestamp")
            if lastrecord:
                logger.info(
                    "Last alertrecord: customer: '%s', alertid: '%s', data: '%s'\n",
                    customer,
                    alertid,
                    RecordSerializer(lastrecord).data,
                )
                return Response(
                    RecordSerializer(lastrecord).data, status=status.HTTP_200_OK
                )
        except Records.DoesNotExist:
            logger_error.error(
                "No alarmvalues: Customer: '%s', alertid: '%s'\n", customer, alertid
            )
            return Response(
                f"No alert record: '{customer}', alertid: '{alertid}'",
                status=status.HTTP_400_BAD_REQUEST,
            )


@api_view(["POST"])
@permission_classes([IsAdminUser, SchemaAccessPermission])
def add_alertrecord(request, customer):
    """Add history of generated alerts"""
    data = request.data
    with schema_context(customer):
        serializer = RecordSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            logger.info(
                "Alert record saved for: '%s', data: %s\n", customer, serializer.data
            )
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        else:
            logger_error.error(
                "Error saving alert record. '%s', error: %s\n",
                customer,
                serializer.errors,
            )
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(["DELETE"])
@handle_customer_notfound
@permission_classes([IsAdminUser])
def delete_alert(request, alertid):
    """Delete a given alert"""
    with schema_context(request.requested_schema):
        try:
            tasks = Alerts.objects.get(alertid=alertid)
            tasks.delete()
            logger.info(
                "[^] Deleted alert from '%s', alertid: %s",
                request.requested_schema,
                alertid,
            )
            return Response("Successfully deleted", status=status.HTTP_200_OK)

        except Alerts.DoesNotExist:
            logger.info(
                "[^] Attempt to delete an invalid alert in '%s', alertid: %s",
                request.requested_schema,
                alertid,
            )
            return Response(
                "Requested AlertId does not exist!", status=status.HTTP_400_BAD_REQUEST
            )

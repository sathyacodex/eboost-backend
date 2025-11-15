import dateutil.parser
import logging

from rest_framework.response import Response
from rest_framework import status
from utils.functions import flexible_permissions
from rest_framework.permissions import IsAuthenticated
from rest_framework.permissions import IsAdminUser
from rest_framework.decorators import api_view, permission_classes
from django_tenants.utils import schema_context
from django_tenants.utils import tenant_context, get_tenant_model

from client.models import Chargers

# django exceptions

from oauthapp.views import SchemaAccessPermission
from utils.functions import handle_customer_notfound
from .serializers import SessionSerializerV2
from .serializers import ConnectorSerializer
from .serializers import ConnectorSerializerV3
from .serializers import ChargersSerializer
from .serializers import ChargersSerializerV2
from .serializers import SessionSerializer

from .models import Session
from .models import Connector
from django.db.models import Max, Subquery, OuterRef

logger_error = logging.getLogger("django_error")
logger = logging.getLogger("django")


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated,SchemaAccessPermission])
def chargerlist(request, siteid):
    """
    Chargerlist attached for a site
    """
    with schema_context(request.requested_schema):
        tasks = Chargers.objects.filter(site_id=siteid).order_by("id")
        serializer = ChargersSerializer(tasks, many=True)
        return Response(serializer.data)


# TODO: Webhook Permission MUST be implemented
@api_view(["POST"])
def webhook_handler(request) -> None:
    """Webhook view for all charger events"""
    # Object type "session" events
    if request.data["object"] == "session":
        # Passing chargerinfo for chargestation lookup
        chargerinfo = get_chargerinfo(request.data["data"]["chargestation"])
        if chargerinfo["charger_id"]:
            request.data["charger_id"] = chargerinfo["charger_id"]
            serializer = SessionSerializerV2(data=request.data)
            with schema_context(chargerinfo["tenant"]):
                if serializer.is_valid():
                    serializer.save()
                    logger.info(
                        "[*] Session updated. Tenant: %s, charger_id: %s",
                        chargerinfo["tenant"],
                        chargerinfo["charger_id"],
                    )
                    return Response(serializer.data, status=status.HTTP_201_CREATED)

                else:
                    logger_error.error(
                        "[^] Could not save Session data. Tenant: '%s', charger_id: '%s', error: %s\n",
                        chargerinfo["tenant"],
                        chargerinfo["charger_id"],
                        serializer.errors,
                    )
                    return Response(
                        serializer.errors, status=status.HTTP_400_BAD_REQUEST
                    )
        else:
            return Response(
                "Requested chargestation not used in any Sites",
                status=status.HTTP_400_BAD_REQUEST,
            )

    # Object type "chargerstation" events
    elif request.data["object"] == "chargestation":
        chargerinfo = get_chargerinfo(request.data["data"]["_id"])
        if chargerinfo["charger_id"]:
            request.data["charger_id"] = chargerinfo["charger_id"]
            serializer = ConnectorSerializer(data=request.data)
            with schema_context(chargerinfo["tenant"]):
                if serializer.is_valid():
                    serializer.save()
                    logger.info(
                        "[*] Chargestation status updated. Tenant: %s, charger_id: %s",
                        chargerinfo["tenant"],
                        chargerinfo["charger_id"],
                    )
                    return Response(serializer.data, status=status.HTTP_201_CREATED)
                else:
                    logger_error.error(
                        "[^] Could not save Chargestation status. Tenant: '%s', charger_id: '%s', error: %s\n",
                        chargerinfo["tenant"],
                        chargerinfo["charger_id"],
                        serializer.errors,
                    )
                    return Response(
                        serializer.errors, status=status.HTTP_400_BAD_REQUEST
                    )
        else:
            return Response(
                "Requested chargestation not used in any Sites",
                status=status.HTTP_400_BAD_REQUEST,
            )
    else:
        logger.warning(
            "[*] Webhook message type: '%s' is not yet supported",
            request.data["object"],
        )
        return Response(
            f"eDRV - webhook message object type of: {request.data['object']}, is not yet supported",
            status=status.HTTP_400_BAD_REQUEST,
        )


def get_chargerinfo(chargestation: str) -> dict:
    """Gets the Site/Charger FK Id for given chargestation"""
    # List of all Chargers attached to give 'chargestation'
    all_charger_info = []
    for tenant in get_tenant_model().objects.all():
        with tenant_context(tenant):
            charger_info = (
                # For incoming JSON, look into which charger is attched to that stationId
                Chargers.objects.filter(station_id=chargestation)
                .values()
                .first()
            )
            if charger_info:
                charger_info["tenant"] = tenant.schema_name
                all_charger_info.append(charger_info)
    if all_charger_info:
        if len(all_charger_info) > 1:
            logger.warning(
                "[^] Found more than 1 ChargerStation: '%s' attached to same Charger. Warning! Only one chargestation will be taken",
                chargestation,
            )
        charger_detail = all_charger_info[0]
        return {"charger_id": charger_detail["id"], "tenant": charger_detail["tenant"]}

    else:
        logger.warning("[^] No Chargers use given ChargeStation: %s", chargestation)
        return {"charger_id": None}


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated,SchemaAccessPermission])
def chargersession(request, chargerid):
    """Saves webhook data for test"""
    requested_schema = request.requested_schema
    from_date = (
        dateutil.parser.isoparse(request.GET.get("from_date"))
        if request.GET.get("from_date")
        else None
    )
    to_date = (
        dateutil.parser.isoparse(request.GET.get("to_date"))
        if request.GET.get("to_date")
        else None
    )

    if from_date is None and to_date is None:
        return Response(
            "'from_date' and 'to_date' must be provided",
            status=status.HTTP_400_BAD_REQUEST,
        )

    with schema_context(requested_schema):
        # If from_date and to_date is given
        if from_date and to_date:
            tasks = Session.objects.filter(
                event_time__gte=from_date,
                event_time__lte=to_date,
                charger_id=chargerid,
            ).order_by("event_time")
        # only from_date is given
        elif from_date:
            tasks = Session.objects.filter(
                event_time__gte=from_date,
                charger_id=chargerid,
            ).order_by("event_time")
        else:
            # If 'from_date' and 'to_date' not provided
            return Response(
                "'from_date' and 'to_date' must be provided",
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = SessionSerializerV2(tasks, many=True)
        return Response(serializer.data)


@api_view(["GET"])
@flexible_permissions([IsAuthenticated,SchemaAccessPermission])
def chargerstatus(request, chargerid):
    """Returns the last known entry of given chargerid"""
    with schema_context(request.requested_schema):
        tasks = Connector.objects.filter(charger_id=chargerid).last()
        serializer = ConnectorSerializer(tasks, many=False)
        return Response(serializer.data)


@api_view(["GET"])
@flexible_permissions([IsAuthenticated,SchemaAccessPermission])
def status_summary(request, chargerid):
    """Returns charger summary for given date-time range"""
    from_date = (
        dateutil.parser.isoparse(request.GET.get("from_date"))
        if request.GET.get("from_date")
        else None
    )
    to_date = (
        dateutil.parser.isoparse(request.GET.get("to_date"))
        if request.GET.get("to_date")
        else None
    )
    # Check if both time are provided
    if from_date is None and to_date is None:
        return Response(
            "'from_date' and 'to_date' must be provided",
            status=status.HTTP_400_BAD_REQUEST,
        )

    with schema_context(request.requested_schema):
        tasks = Connector.objects.filter(
            charger_id=chargerid,
            event_time__gte=from_date,
            event_time__lte=to_date,
        ).order_by("event_time")
        serializer = ConnectorSerializer(tasks, many=True)
        return Response(serializer.data)


@api_view(["DELETE"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated,SchemaAccessPermission])
def delete_charger(request, chargerid):
    """Delete a given charger id"""
    with schema_context(request.requested_schema):
        tasks = Chargers.objects.get(id=chargerid)
        tasks.delete()
        return Response("Successfully deleted", status=status.HTTP_200_OK)


@api_view(["GET"])
@flexible_permissions([IsAuthenticated,SchemaAccessPermission])
def detailed_summary(request, customer):
    """Returns charger summary for a given date-time range and optionally filters by siteId"""
    from_date = (
        dateutil.parser.isoparse(request.GET.get("from_date"))
        if request.GET.get("from_date")
        else None
    )
    to_date = (
        dateutil.parser.isoparse(request.GET.get("to_date"))
        if request.GET.get("to_date")
        else None
    )
    site_id = request.GET.get("siteId", None)  # Optional siteId filter

    # Validate required date parameters
    if from_date is None or to_date is None:
        return Response(
            "'from_date' and 'to_date' must be provided",
            status=status.HTTP_400_BAD_REQUEST,
        )

    with schema_context(customer):
        # Base queryset for Chargers
        chargers_query = Chargers.objects.all()

        # Apply siteId filter if provided
        if site_id:
            chargers_query = chargers_query.filter(site_id=site_id)

        # Fetch all sessions for the filtered chargers within the date range
        all_sessions = Session.objects.filter(
            charger__in=chargers_query,
            event_time__gte=from_date,
            event_time__lte=to_date,
        ).order_by("event_time")

        # Subquery to find the latest event time for connectors grouped by charger
        latest_event_times = Connector.objects.filter(
            charger=OuterRef("charger"),
            # event_time__gte=from_date,
            # event_time__lte=to_date,
        ).order_by("-event_time")

        # Subquery to fetch the latest event time for each connector
        latest_connector = latest_event_times.values("event_time")[:1]

        # Fetch connector statuses with the latest event time for each charger
        all_connector_status = Connector.objects.filter(
            charger__in=chargers_query,
            event_time=Subquery(latest_connector),
        ).order_by("charger", "-event_time")

        # Serialize the data
        session_serializer = SessionSerializer(all_sessions, many=True)
        connector_serializer = ConnectorSerializerV3(all_connector_status, many=True)
        charger_serializer = ChargersSerializerV2(chargers_query, many=True)

        # Combine serialized data into the response
        data = {
            "session": session_serializer.data,
            "connector": connector_serializer.data,
            "all_connected_chargers": charger_serializer.data,
        }

        return Response(data, status=status.HTTP_200_OK)
